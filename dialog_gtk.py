"""
GTK UI components for Dream Prompter dialog
Handles all GTK interface creation and layout
"""

import os
from typing import ClassVar

from gi.repository import GLib, GObject, Gtk, Pango

from i18n import _, ngettext
from model_settings import ModelParameterManager
from models import REPLICATE, ParameterType
from models.factory import get_model_by_name, get_models_for_context
from models.ratings import MODEL_INFO


class ModelPicker(Gtk.MenuButton):
    """
    Model dropdown that opens a scrollable table of modes, ratings and
    prices. Keeps the Gtk.ComboBoxText calls the dialog relies on:
    get/set_active_id and the "changed" signal.
    """

    __gsignals__: ClassVar[dict] = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ())
    }

    def __init__(self):
        super().__init__()
        self._active_id = None
        # Model id, visible columns, then generate/edit ratings and prices
        self.store = Gtk.ListStore(str, str, str, str, str, int, int, str, str)

        self._label = Gtk.Label(xalign=0)
        self._label.set_ellipsize(Pango.EllipsizeMode.END)
        button_box = Gtk.Box(spacing=6)
        button_box.pack_start(self._label, True, True, 0)
        arrow = Gtk.Image.new_from_icon_name(
            "pan-down-symbolic", Gtk.IconSize.BUTTON
        )
        button_box.pack_start(arrow, False, False, 0)
        self.add(button_box)

        self.view = Gtk.TreeView(model=self.store)
        self.view.set_activate_on_single_click(True)
        self.view.connect("row-activated", self._on_row_activated)
        titles = (_("Model"), _("Modes"), "★ " + _("Rating"), _("Price"))
        for column, title in enumerate(titles, start=1):
            renderer = Gtk.CellRendererText()
            if column > 2:
                renderer.set_property("xalign", 1.0)
            self.view.append_column(
                Gtk.TreeViewColumn(title, renderer, text=column)
            )

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_propagate_natural_width(True)
        scrolled.set_min_content_height(360)
        scrolled.add(self.view)

        note = Gtk.Label(xalign=0)
        note.set_line_wrap(True)
        note.set_max_width_chars(60)
        note_text = _(
            "Rating: arena.ai score ({date}), higher is better. Price: USD "
            "per image at default settings. Both are for the current "
            "operation mode."
        ).format(date="2026-11")
        note.set_markup(f"<small>{GLib.markup_escape_text(note_text)}</small>")
        note.get_style_context().add_class("dim-label")

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        content.set_border_width(6)
        content.pack_start(scrolled, True, True, 0)
        content.pack_start(note, False, False, 0)
        content.show_all()
        popover = Gtk.Popover()
        popover.add(content)
        self.set_popover(popover)

    def append(self, model):
        """Add a row for a model; show_mode fills in rating and price"""
        gen_rating, edit_rating, gen_price, edit_price = MODEL_INFO.get(
            model.name, (None, None, None, None)
        )
        if model.supports_generation() and model.supports_editing():
            modes = _("Generate + Edit")
        elif model.supports_generation():
            modes = _("Generate")
        else:
            modes = _("Edit")
        if not model.supports_generation():
            gen_rating = gen_price = None
        if not model.supports_editing():
            edit_rating = edit_price = None
        # -1 sorts unrated models and unsupported modes last
        self.store.append(
            [model.name, model.display_name, modes, "", ""]
            + [gen_rating or -1, edit_rating or -1]
            + [gen_price or "–", edit_price or "–"]
        )

    def show_mode(self, mode):
        """Show each model's rating and price for a mode, best first"""
        rating, price = (5, 7) if mode == "generate" else (6, 8)
        store = self.store
        for row in store:
            row[3] = str(row[rating]) if row[rating] > 0 else "–"
            row[4] = row[price]
        order = sorted(
            range(len(store)),
            key=lambda index: (-store[index][rating], store[index][1]),
        )
        store.reorder(order)
        selected = self.view.get_selection().get_selected()[1]
        if selected:
            path = store.get_path(selected)
            self.view.scroll_to_cell(path, None, False, 0, 0)

    def get_active_id(self):
        """Selected model name, like Gtk.ComboBox.get_active_id"""
        return self._active_id

    def set_active_id(self, model_id):
        """Select a model, emitting "changed" when it differs"""
        for row in self.store:
            if row[0] != model_id:
                continue
            self.view.get_selection().select_iter(row.iter)
            self.view.scroll_to_cell(row.path, None, False, 0, 0)
            self._label.set_text(row[1])
            if model_id != self._active_id:
                self._active_id = model_id
                self.emit("changed")
            return True
        return False

    def _on_row_activated(self, _view, path, _column):
        self.set_active_id(self.store[path][0])
        self.get_popover().popdown()


class DreamPrompterUI:
    """Handles all GTK UI creation and layout"""

    def __init__(self):
        self.selected_files = []
        self.event_handler = None

        self.api_key_entry = None
        self.api_key_title_label = None
        self.api_key_help_label = None
        self.toggle_visibility_btn = None
        self.edit_mode_radio = None
        self.generate_mode_radio = None
        self.prompt_textview = None
        self.prompt_buffer = None
        self.file_chooser_btn = None
        self.files_info_label = None
        self.clear_files_btn = None
        self.files_listbox = None
        self.images_help_label = None
        self.cancel_btn = None
        self.generate_btn = None
        self.status_label = None
        self.progress_bar = None
        self.model_dropdown = None
        self.model_description_label = None
        self.model_settings_section = None
        self.model_settings_widgets = {}

    def build_interface(self, parent_dialog):
        """Build the main plugin interface with two-column layout"""
        if not parent_dialog:
            return

        has_image = bool(parent_dialog.image and parent_dialog.drawable)
        self.set_has_image(has_image)

        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        main_box.set_margin_top(16)
        main_box.set_margin_bottom(16)
        main_box.set_margin_start(16)
        main_box.set_margin_end(16)

        try:
            columns_box = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL, spacing=16
            )
            columns_box.set_homogeneous(True)

            left_column = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL, spacing=16
            )
            left_column.set_size_request(300, -1)

            api_key_section = self._create_api_key_section()
            left_column.pack_start(api_key_section, False, False, 0)

            model_section = self._create_model_selection_section()
            left_column.pack_start(model_section, False, False, 0)

            mode_section = self._create_mode_section()
            left_column.pack_start(mode_section, False, False, 0)

            prompt_section = self._create_prompt_section()
            left_column.pack_start(prompt_section, True, True, 0)

            columns_box.pack_start(left_column, True, True, 0)

            right_column = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL, spacing=16
            )
            right_column.set_size_request(300, -1)

            model_settings_section = self._create_model_settings_section()
            right_column.pack_start(model_settings_section, False, False, 0)

            images_section = self._create_additional_images_section()
            right_column.pack_start(images_section, True, True, 0)

            columns_box.pack_start(right_column, True, True, 0)

            main_box.pack_start(columns_box, True, True, 0)

            buttons_section = self._create_buttons_section()
            main_box.pack_start(buttons_section, False, False, 0)

            status_section = self._create_status_section()
            main_box.pack_start(status_section, False, False, 0)

            parent_dialog.get_content_area().add(main_box)
        except Exception as e:
            print(f"Error building interface: {e}")

    def get_selected_model(self):
        """Get the currently selected model name"""
        if self.model_dropdown:
            return self.model_dropdown.get_active_id()
        return None

    def reset_progress(self):
        """Reset progress bar to zero"""
        if self.progress_bar:
            self.progress_bar.set_fraction(0.0)

    def set_api_key_provider(self, provider, api_key: str):
        """Show the API key entry for a provider, filled with its key"""
        if not self.api_key_entry:
            return
        name = provider.name
        title = _("{provider} API Key").format(provider=name)
        self.api_key_title_label.set_markup(f"<b>{title}</b>")
        self.api_key_entry.set_placeholder_text(
            _("Enter your {provider} API key").format(provider=name)
        )
        self.api_key_entry.set_text(api_key)
        help_text = _('Get your API key from <a href="{url}">{provider}</a>')
        help_text = help_text.format(url=provider.key_url, provider=name)
        self.api_key_help_label.set_markup(f"<small>{help_text}</small>")

    def set_has_image(self, has_image: bool):
        """Set whether an image is available and refresh model list"""
        self.has_image = has_image

    def set_selected_model(self, model_name):
        """Set the selected model"""
        if self.model_dropdown and model_name:
            self.model_dropdown.set_active_id(model_name)
            model = get_model_by_name(model_name)
            if model:
                self.update_model_description(model)
                self.update_model_settings_ui(model)

    def set_ui_enabled(self, enabled=True):
        """Enable/disable UI controls"""
        if self.api_key_entry:
            self.api_key_entry.set_sensitive(enabled)
        if self.toggle_visibility_btn:
            self.toggle_visibility_btn.set_sensitive(enabled)
        if self.model_dropdown:
            self.model_dropdown.set_sensitive(enabled)
        if self.edit_mode_radio:
            self.edit_mode_radio.set_sensitive(enabled)
        if self.generate_mode_radio:
            self.generate_mode_radio.set_sensitive(enabled)
        if self.prompt_textview:
            self.prompt_textview.set_sensitive(enabled)
        if self.file_chooser_btn:
            self.file_chooser_btn.set_sensitive(enabled)
        if self.clear_files_btn:
            self.clear_files_btn.set_sensitive(enabled)
        if self.files_listbox:
            self.files_listbox.set_sensitive(enabled)
        if self.generate_btn:
            self.generate_btn.set_sensitive(enabled)

    def toggle_api_key_visibility(self, button):
        """Toggle API key visibility and update button icon"""
        if not self.api_key_entry:
            return

        is_visible = button.get_active()
        self.api_key_entry.set_visibility(is_visible)

        icon_name = (
            "view-reveal-symbolic" if is_visible else "view-conceal-symbolic"
        )
        button.get_image().set_from_icon_name(icon_name, Gtk.IconSize.BUTTON)

    def update_files_display(self):
        """Update the files display"""
        if not self.selected_files:
            self._update_empty_files_display()
        else:
            self._update_files_with_content()

    def update_mode_sensitivity(self, model, current_mode: str):
        """Update mode sensitivity based on model capabilities AND context"""
        if (
            not model
            or not self.edit_mode_radio
            or not self.generate_mode_radio
        ):
            return

        edit_supported = model.supports_editing()
        generate_supported = model.supports_generation()

        edit_enabled = edit_supported and self.has_image
        generate_enabled = generate_supported

        self.edit_mode_radio.set_sensitive(edit_enabled)
        self.generate_mode_radio.set_sensitive(generate_enabled)

        if current_mode == "edit" and not edit_enabled and generate_enabled:
            self.generate_mode_radio.set_active(True)
        elif (
            current_mode == "generate" and not generate_enabled and edit_enabled
        ):
            self.edit_mode_radio.set_active(True)

    def update_model_description(self, model):
        """Update the model description help text"""
        if self.model_description_label and model:
            markup = f"<small>{model.description}</small>"
            self.model_description_label.set_markup(markup)

    def update_model_settings_ui(self, model, current_mode=None):
        """Update the model settings UI for the selected model"""
        if not self.model_settings_section:
            return

        if current_mode is None and self.event_handler:
            current_mode = self.event_handler.dialog.get_current_mode()

        for child in self.model_settings_section.get_children():
            self.model_settings_section.remove(child)
        self.model_settings_widgets.clear()

        if not model:
            self.model_settings_section.hide()
            return

        param_definitions = model.get_parameter_definitions()
        if not param_definitions:
            self.model_settings_section.set_visible(False)
            return

        filtered_params = []
        if current_mode:
            for param_def in param_definitions:
                if param_def.supports_mode(current_mode):
                    filtered_params.append(param_def)
        else:
            filtered_params = param_definitions

        if not filtered_params:
            self.model_settings_section.set_visible(False)
            return

        title_label = Gtk.Label()
        title_label.set_markup(f"<b>{_('Model Settings')}</b>")
        title_label.set_halign(Gtk.Align.START)
        self.model_settings_section.pack_start(title_label, False, False, 0)

        try:
            manager = ModelParameterManager(model.name)
            current_values = manager.get_all_parameter_values()
        except Exception as e:
            print(f"Error loading model settings: {e}")
            current_values = {}

        for param_def in filtered_params:
            param_name = param_def.name
            current_value = current_values.get(param_name)
            param_container = self._create_parameter_widget(
                param_def, current_value
            )
            if param_container:
                self.model_settings_section.pack_start(
                    param_container, False, False, 0
                )

        self.model_settings_section.set_visible(True)
        self.model_settings_section.show_all()

    def update_status(self, message, percentage=None):
        """Update status display"""
        if self.status_label:
            self.status_label.set_text(message)

        if percentage is not None:
            if self.progress_bar:
                self.progress_bar.set_fraction(percentage)
        else:
            if self.progress_bar:
                self.progress_bar.pulse()

    def _clear_existing_file_rows(self):
        """Clear existing file rows from the listbox"""
        if self.files_listbox:
            for child in self.files_listbox.get_children():
                self.files_listbox.remove(child)

    def _create_additional_images_section(self):
        """Create additional images selection section"""
        section_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        title_label = Gtk.Label()
        title_label.set_markup(f"<b>{_('Additional Images (Optional)')}</b>")
        title_label.set_halign(Gtk.Align.START)
        section_box.pack_start(title_label, False, False, 0)

        files_container = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=8
        )

        self.file_chooser_btn = Gtk.Button()
        self.file_chooser_btn.set_label(_("Select Images..."))
        icon = Gtk.Image.new_from_icon_name(
            "document-open-symbolic", Gtk.IconSize.BUTTON
        )
        self.file_chooser_btn.set_image(icon)
        files_container.pack_start(self.file_chooser_btn, False, False, 0)

        self.files_info_label = Gtk.Label()
        self.files_info_label.set_text(_("No additional images selected"))
        self.files_info_label.set_halign(Gtk.Align.START)
        style_context = self.files_info_label.get_style_context()
        style_context.add_class("dim-label")
        files_container.pack_start(self.files_info_label, True, True, 0)

        self.clear_files_btn = Gtk.Button()
        clear_icon = Gtk.Image.new_from_icon_name(
            "edit-clear-symbolic", Gtk.IconSize.BUTTON
        )
        self.clear_files_btn.set_image(clear_icon)
        self.clear_files_btn.set_tooltip_text(_("Clear selected files"))
        self.clear_files_btn.set_sensitive(False)
        files_container.pack_start(self.clear_files_btn, False, False, 0)

        section_box.pack_start(files_container, False, False, 0)

        self.files_listbox = Gtk.ListBox()
        self.files_listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.files_listbox.get_style_context().add_class("content")
        self.files_listbox.set_visible(False)
        section_box.pack_start(self.files_listbox, False, False, 0)

        self.images_help_label = Gtk.Label()
        self.images_help_label.set_halign(Gtk.Align.START)
        self.images_help_label.set_line_wrap(True)
        section_box.pack_start(self.images_help_label, False, False, 0)

        return section_box

    def _create_api_key_section(self):
        """Create API key input section"""
        section_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        self.api_key_title_label = Gtk.Label()
        self.api_key_title_label.set_halign(Gtk.Align.START)
        section_box.pack_start(self.api_key_title_label, False, False, 0)

        key_container = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=8
        )

        self.api_key_entry = Gtk.Entry()
        self.api_key_entry.set_visibility(False)
        self.api_key_entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        key_container.pack_start(self.api_key_entry, True, True, 0)

        self.toggle_visibility_btn = Gtk.ToggleButton()
        self.toggle_visibility_btn.set_image(
            Gtk.Image.new_from_icon_name(
                "view-conceal-symbolic", Gtk.IconSize.BUTTON
            )
        )
        tooltip_text = _("Show/Hide API key")
        self.toggle_visibility_btn.set_tooltip_text(tooltip_text)
        key_container.pack_start(self.toggle_visibility_btn, False, False, 0)

        section_box.pack_start(key_container, False, False, 0)

        self.api_key_help_label = Gtk.Label()
        self.api_key_help_label.set_halign(Gtk.Align.START)
        self.api_key_help_label.set_line_wrap(True)
        section_box.pack_start(self.api_key_help_label, False, False, 0)

        self.set_api_key_provider(REPLICATE, "")
        return section_box

    def _create_buttons_section(self):
        """Create action buttons section"""
        buttons_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=12
        )
        buttons_box.set_halign(Gtk.Align.CENTER)

        self.cancel_btn = Gtk.Button()
        self.cancel_btn.set_label(_("Cancel"))
        self.cancel_btn.set_size_request(100, -1)
        buttons_box.pack_start(self.cancel_btn, False, False, 0)

        self.generate_btn = Gtk.Button()
        self.generate_btn.set_label(_("Generate Edit"))
        gen_icon = Gtk.Image.new_from_icon_name(
            "applications-graphics-symbolic", Gtk.IconSize.BUTTON
        )
        self.generate_btn.set_image(gen_icon)
        generate_style = self.generate_btn.get_style_context()
        generate_style.add_class("suggested-action")
        self.generate_btn.set_size_request(150, -1)
        buttons_box.pack_start(self.generate_btn, False, False, 0)

        return buttons_box

    def _create_file_box(self, filename, file_path):
        """Create the horizontal box for a file entry"""
        orientation = Gtk.Orientation.HORIZONTAL
        file_box = Gtk.Box(orientation=orientation, spacing=8)
        file_box.set_margin_top(3)
        file_box.set_margin_bottom(3)
        file_box.set_margin_start(6)
        file_box.set_margin_end(6)

        icon = Gtk.Image.new_from_icon_name(
            "image-x-generic-symbolic", Gtk.IconSize.SMALL_TOOLBAR
        )
        file_box.pack_start(icon, False, False, 0)

        label = Gtk.Label()
        label.set_text(filename)
        label.set_halign(Gtk.Align.START)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        file_box.pack_start(label, True, True, 0)

        remove_btn = self._create_remove_button(file_path)
        file_box.pack_start(remove_btn, False, False, 0)

        return file_box

    def _create_file_rows(self):
        """Create rows for each selected file"""
        if not self.files_listbox:
            return

        for file_path in self.selected_files:
            row = self._create_single_file_row(file_path)
            self.files_listbox.add(row)

    def _create_model_selection_section(self):
        """Create AI model selection section"""
        section_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        title_label = Gtk.Label()
        title_label.set_markup(f"<b>{_('AI Model')}</b>")
        title_label.set_halign(Gtk.Align.START)
        section_box.pack_start(title_label, False, False, 0)

        self.model_dropdown = ModelPicker()

        available_models = get_models_for_context(self.has_image)
        sorted_models = sorted(
            available_models.values(), key=lambda model: model.display_name
        )

        for model in sorted_models:
            self.model_dropdown.append(model)

        section_box.pack_start(self.model_dropdown, False, False, 0)

        self.model_description_label = Gtk.Label()
        self.model_description_label.set_halign(Gtk.Align.START)
        self.model_description_label.set_line_wrap(True)
        self.model_description_label.get_style_context().add_class("dim-label")
        section_box.pack_start(self.model_description_label, False, False, 0)

        if sorted_models:
            self.model_dropdown.set_active_id(sorted_models[0].name)
            self.update_model_description(sorted_models[0])

        return section_box

    def _create_model_settings_section(self):
        """Create model-specific settings section"""
        orientation = Gtk.Orientation.VERTICAL
        self.model_settings_section = Gtk.Box(
            orientation=orientation, spacing=6
        )
        return self.model_settings_section

    def _create_mode_section(self):
        """Create mode selection section"""
        section_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        title_label = Gtk.Label()
        title_label.set_markup(f"<b>{_('Operation Mode')}</b>")
        title_label.set_halign(Gtk.Align.START)
        section_box.pack_start(title_label, False, False, 0)

        radio_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)

        self.edit_mode_radio = Gtk.RadioButton.new_with_label(
            None, _("Edit Image")
        )
        radio_box.pack_start(self.edit_mode_radio, False, False, 0)

        self.generate_mode_radio = Gtk.RadioButton.new_with_label_from_widget(
            self.edit_mode_radio, _("Generate Image")
        )
        radio_box.pack_start(self.generate_mode_radio, False, False, 0)

        section_box.pack_start(radio_box, False, False, 0)

        return section_box

    def _create_parameter_widget(self, param_def, current_value):
        """Create a widget for a single parameter"""
        container = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        label = Gtk.Label()
        label.set_text(param_def.label + ":")
        label.set_halign(Gtk.Align.START)
        label.set_xalign(0.0)
        label.set_size_request(120, -1)
        container.pack_start(label, False, False, 0)

        widget = None

        if param_def.param_type == ParameterType.CHOICE:
            widget = Gtk.ComboBoxText()
            for choice in param_def.choices:
                widget.append(str(choice), str(choice))
            if current_value is not None:
                widget.set_active_id(str(current_value))
            else:
                widget.set_active_id(str(param_def.default_value))
            widget.connect(
                "changed", self._on_parameter_changed, param_def.name
            )

        elif param_def.param_type == ParameterType.BOOLEAN:
            widget = Gtk.CheckButton()
            default_val = param_def.default_value
            value = (
                bool(current_value)
                if current_value is not None
                else default_val
            )
            widget.set_active(value)
            widget.connect(
                "toggled", self._on_parameter_changed, param_def.name
            )

        elif param_def.param_type == ParameterType.INTEGER:
            min_val = (
                param_def.min_value if param_def.min_value is not None else 0
            )
            max_val = (
                param_def.max_value
                if param_def.max_value is not None
                else 10000
            )
            step = param_def.step if param_def.step is not None else 1

            default_val = param_def.default_value
            value = current_value if current_value is not None else default_val
            adjustment = Gtk.Adjustment(
                value=value,
                lower=min_val,
                upper=max_val,
                step_increment=step,
                page_increment=step * 10,
            )
            widget = Gtk.SpinButton()
            widget.set_adjustment(adjustment)
            widget.set_digits(0)
            widget.connect(
                "value-changed", self._on_parameter_changed, param_def.name
            )

        elif param_def.param_type == ParameterType.FLOAT:
            min_val = (
                param_def.min_value if param_def.min_value is not None else 0.0
            )
            max_val = (
                param_def.max_value
                if param_def.max_value is not None
                else 100.0
            )
            step = param_def.step if param_def.step is not None else 0.1

            default_val = param_def.default_value
            value = current_value if current_value is not None else default_val
            adjustment = Gtk.Adjustment(
                value=value,
                lower=min_val,
                upper=max_val,
                step_increment=step,
                page_increment=step * 10,
            )
            widget = Gtk.SpinButton()
            widget.set_adjustment(adjustment)
            widget.set_digits(2)
            widget.connect(
                "value-changed", self._on_parameter_changed, param_def.name
            )

        elif param_def.param_type == ParameterType.STRING:
            widget = Gtk.Entry()
            text_value = (
                str(current_value)
                if current_value is not None
                else str(param_def.default_value)
            )
            widget.set_text(text_value)
            if param_def.is_secret:
                widget.set_visibility(False)
                widget.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            widget.connect(
                "changed", self._on_parameter_changed, param_def.name
            )

        if widget:
            container.pack_start(widget, True, True, 0)
            self.model_settings_widgets[param_def.name] = widget

            if param_def.description:
                widget.set_tooltip_text(param_def.description)
                label.set_tooltip_text(param_def.description)

        return container

    def _create_prompt_section(self):
        """Create prompt input section"""
        section_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        title_label = Gtk.Label()
        title_label.set_markup(f"<b>{_('AI Prompt')}</b>")
        title_label.set_halign(Gtk.Align.START)
        section_box.pack_start(title_label, False, False, 0)

        scroll_window = Gtk.ScrolledWindow()
        scroll_window.set_policy(
            Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC
        )
        scroll_window.set_min_content_height(120)

        self.prompt_textview = Gtk.TextView()
        self.prompt_textview.set_wrap_mode(Gtk.WrapMode.WORD)
        self.prompt_buffer = self.prompt_textview.get_buffer()

        scroll_window.add(self.prompt_textview)
        section_box.pack_start(scroll_window, True, True, 0)

        return section_box

    def _create_remove_button(self, file_path):
        """Create remove button for a file"""
        remove_btn = Gtk.Button()
        del_icon = Gtk.Image.new_from_icon_name(
            "edit-delete-symbolic", Gtk.IconSize.MENU
        )
        remove_btn.set_image(del_icon)
        remove_btn.set_relief(Gtk.ReliefStyle.NONE)

        if self.event_handler:
            remove_btn.connect(
                "clicked", self.event_handler.on_remove_file, file_path
            )

        return remove_btn

    def _create_single_file_row(self, file_path):
        """Create a single file row widget"""
        filename = self._get_display_filename(file_path)

        row = Gtk.ListBoxRow()
        file_box = self._create_file_box(filename, file_path)
        row.add(file_box)
        return row

    def _create_status_section(self):
        """Create status display section"""
        section_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        self.status_label = Gtk.Label()
        self.status_label.set_text(_("Ready"))
        self.status_label.set_halign(Gtk.Align.FILL)
        self.status_label.set_line_wrap(True)
        self.status_label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.status_label.set_max_width_chars(70)
        self.status_label.set_xalign(0)
        self.status_label.get_style_context().add_class("dim-label")
        section_box.pack_start(self.status_label, False, False, 0)

        self.progress_bar = Gtk.ProgressBar()
        self.progress_bar.set_show_text(False)
        self.progress_bar.set_fraction(0.0)
        section_box.pack_start(self.progress_bar, False, False, 0)

        return section_box

    def _get_display_filename(self, file_path):
        """Get filename with size info for display"""
        filename = os.path.basename(file_path)

        try:
            file_size = os.path.getsize(file_path)
            size_mb = file_size / (1024 * 1024)
            model_name = self.get_selected_model()
            model = get_model_by_name(model_name) if model_name else None

            if (
                model
                and model.supported_mime_types
                and size_mb > model.max_file_size_mb
            ):
                size_warning = _("⚠️ ({size:.1f} MiB - Max Size Exceeded)")
                filename += " " + size_warning.format(size=size_mb)
            elif size_mb >= 0.1:
                size_text = _("({size:.1f} MiB)").format(size=size_mb)
                filename += " " + size_text
            else:
                size_kb = file_size / 1024
                filename += " " + _("({size:.0f} KiB)").format(size=size_kb)
        except Exception:
            pass

        return filename

    def _on_parameter_changed(self, widget, param_name):
        """Handle parameter value changes"""
        try:
            selected_model_name = self.get_selected_model()
            if not selected_model_name:
                return

            model = get_model_by_name(selected_model_name)
            if not model:
                return

            manager = ModelParameterManager(selected_model_name)

            param_def = None
            for p in model.get_parameter_definitions():
                if p.name == param_name:
                    param_def = p
                    break

            if not param_def:
                return

            if param_def.param_type == ParameterType.CHOICE:
                value = widget.get_active_id()
            elif param_def.param_type == ParameterType.BOOLEAN:
                value = widget.get_active()
            elif param_def.param_type in [
                ParameterType.INTEGER,
                ParameterType.FLOAT,
            ]:
                value = widget.get_value()
                if param_def.param_type == ParameterType.INTEGER:
                    value = int(value)
            elif param_def.param_type == ParameterType.STRING:
                value = widget.get_text()
            else:
                return

            manager.set_parameter_value(param_name, value)

        except Exception as e:
            print(f"Error handling parameter change: {e}")

    def _show_files_list(self):
        """Make the files list visible"""
        if self.files_listbox:
            self.files_listbox.set_visible(True)
            self.files_listbox.show_all()

    def _update_empty_files_display(self):
        """Update display when no files are selected"""
        if self.files_info_label:
            self.files_info_label.set_text(_("No additional images selected"))
        if self.files_listbox:
            self.files_listbox.set_visible(False)
        if self.clear_files_btn:
            self.clear_files_btn.set_sensitive(False)

    def _update_files_info_label(self):
        """Update the info label with file count"""
        if not self.files_info_label:
            return

        count = len(self.selected_files)
        text = ngettext(
            "{count} image selected", "{count} images selected", count
        ).format(count=count)

        self.files_info_label.set_text(text)

        if self.clear_files_btn:
            self.clear_files_btn.set_sensitive(True)

    def _update_files_with_content(self):
        """Update display when files are selected"""
        self._update_files_info_label()
        self._clear_existing_file_rows()
        self._create_file_rows()
        self._show_files_list()
