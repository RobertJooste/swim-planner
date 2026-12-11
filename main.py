import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.filedialog import asksaveasfilename

from database import Database, RATING_ALL, RATING_UNRATED
from export import (EXTENSIONS, FORMATS, PDF_AVAILABLE, PlanHeader, default_filename,
                    today, write_export)
from plan_logic import (exercise_total, format_exercise, parse_distance, plan_total,
                        section_total, serialize_plan)


class SwimTrainingPlanner:
    VERSION = "1.0.0-beta"

    def __init__(self, root):
        self.root = root
        self.root.title(f"Swim Training Planner v{self.VERSION}")
        self.root.geometry("800x600")
        self.current_training_id = None
        self.exercise_defaults = {}

        self.db = Database()
        self.categories = self.db.get_categories()
        self.create_menu()

        self.colors = {
            'bg_primary': '#f0f0f0',
            'bg_secondary': '#ffffff',
            'bg_accent': '#e6e9ed',
            'text_primary': '#333333',
            'text_secondary': '#666666',
            'button_bg': '#4a90e2',
            'button_fg': '#ffffff',
            'button_active': '#357abd',
            'remove_button_bg': '#e74c3c',
            'remove_button_active': '#c0392b'
        }

        self.symbols = {'up': '↑', 'down': '↓'}

        self.main_container = ttk.Frame(root, style='TFrame')
        self.main_container.pack(fill=tk.BOTH, expand=True)

        self.header = ttk.Frame(self.main_container, style='TFrame')
        self.header.pack(fill=tk.X, padx=20, pady=10)

        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TFrame', background=self.colors['bg_primary'])
        style.configure('TLabel', background=self.colors['bg_primary'], foreground=self.colors['text_primary'])
        style.configure('TButton', padding=10, background=self.colors['button_bg'], foreground=self.colors['button_fg'])
        style.configure('Header.TLabel', font=('Helvetica', 16, 'bold'), foreground='black')
        style.configure('Section.TLabelframe', background=self.colors['bg_primary'])
        style.configure('Details.TLabel', background=self.colors['bg_secondary'], foreground=self.colors['text_primary'])
        style.configure('Stats.TLabel', background=self.colors['bg_secondary'], foreground=self.colors['text_primary'])

        try:
            style.layout('TButton', [
                ('Button.focus', {'children': [
                    ('Button.rounded', {'children': [
                        ('Button.padding', {'children': [
                            ('Button.label', {'side': 'left', 'expand': 1})
                        ]})
                    ]})
                ]})
            ])
        except Exception:
            pass

        ttk.Label(self.header, text="Swim Training Planner", style='Header.TLabel').pack(side=tk.LEFT)

        self.toolbar = ttk.Frame(self.main_container, style='TFrame')
        self.toolbar.pack(fill=tk.X, padx=20, pady=5)

        ttk.Button(self.toolbar, text="Add New Section", command=self.add_section).pack(side=tk.LEFT, padx=5)
        ttk.Button(self.toolbar, text="Save Training", command=self.save_training).pack(side=tk.LEFT, padx=5)
        ttk.Button(self.toolbar, text="Load Training", command=self.load_training).pack(side=tk.LEFT, padx=5)
        ttk.Button(self.toolbar, text="New from Template",
                   command=lambda: self.load_training(templates_only=True)).pack(side=tk.LEFT, padx=5)
        ttk.Button(self.toolbar, text="Export Plan", command=self.export_plan).pack(side=tk.LEFT, padx=5)

        self.sections_frame = ttk.Frame(self.main_container, style='TFrame')
        self.sections_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        self.canvas = tk.Canvas(self.sections_frame, bg='white')
        self.scrollbar = ttk.Scrollbar(self.sections_frame, orient=tk.VERTICAL, command=self.canvas.yview)
        self.scrollable_frame = ttk.Frame(self.canvas, style='TFrame')

        self.scrollable_frame.bind("<Configure>", lambda e: self._update_scrollbar_visibility())

        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind_all("<Button-4>", self._on_mousewheel)
        self.canvas.bind_all("<Button-5>", self._on_mousewheel)

        self.canvas_frame = self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.sections = []
        self.section_count = 0

        self.add_section()

        self.status_bar = ttk.Frame(self.main_container, style='TFrame')
        self.status_bar.pack(fill=tk.X, padx=20, pady=10)

        self.total_distance_label = ttk.Label(
            self.status_bar,
            text="Total Distance: 0m",
            font=('Helvetica', 12, 'bold'),
            style='TLabel'
        )
        self.total_distance_label.pack(side=tk.RIGHT, padx=10)

        self.toolbar.pack(fill=tk.X, padx=20, pady=5)
        self.sections_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        self.status_bar.pack(fill=tk.X, padx=20, pady=10)

    def get_exercise_suggestions(self, partial_text=''):
        try:
            results = self.db.exercise_suggestions(partial_text)
        except Exception as e:
            print(f"Error getting exercise suggestions: {e}")
            return []

        suggestions = []
        for desc, category, default_distance in results:
            display_text = f"{desc} ({category})" if category else desc
            suggestions.append(display_text)
            self.exercise_defaults[display_text] = {
                'description': desc,
                'category': category,
                'default_distance': default_distance
            }
        return suggestions

    def update_exercise_usage(self, description, distance=None):
        """Count one use of an exercise; a parseable distance becomes its default distance."""
        if isinstance(distance, str):
            try:
                distance = parse_distance(distance)
            except ValueError as e:
                print(f"Error converting distance: {e}")
                distance = None
        try:
            self.db.record_exercise_usage(description, distance)
        except Exception as e:
            print(f"Error updating exercise usage: {e}")

    def on_exercise_select(self, event, combobox, distance_entry):
        selected = combobox.get()
        if selected in self.exercise_defaults:
            defaults = self.exercise_defaults[selected]
            if defaults['default_distance']:
                distance_entry.delete(0, tk.END)
                distance_entry.insert(0, f"{defaults['default_distance']}m")

    def _update_suggestions(self, event, combobox):
        current_text = combobox.get()
        suggestions = self.get_exercise_suggestions(current_text)
        if not suggestions and current_text:
            suggestions = self.get_exercise_suggestions()
        combobox['values'] = suggestions or []

    def create_exercise_combobox(self, parent, distance_entry):
        combobox = ttk.Combobox(parent, width=30)
        combobox['values'] = self.get_exercise_suggestions() or []
        combobox.bind('<KeyRelease>', lambda e: self._update_suggestions(e, combobox))
        combobox.bind('<<ComboboxSelected>>', lambda e: self.on_exercise_select(e, combobox, distance_entry))
        if not hasattr(self, 'comboboxes'):
            self.comboboxes = []
        self.comboboxes.append(combobox)
        return combobox

    def add_section(self):
        self.section_count += 1

        section = ttk.LabelFrame(
            self.scrollable_frame,
            text=f"Section {self.section_count}",
            style='Section.TLabelframe'
        )
        section.pack(fill=tk.X, padx=5, pady=5)

        grid_container = tk.Frame(section)
        grid_container.pack(fill=tk.X, padx=5, pady=5)

        for i in range(5):
            grid_container.grid_columnconfigure(i, weight=0, minsize=0)

        column_widths = {'amount': 8, 'distance': 12, 'description': 40, 'rest': 12}

        headers = ['Amount', 'Distance', 'Description', 'Rest Time']
        for i, header in enumerate(headers):
            width = column_widths['description'] if i == 2 else column_widths['amount']
            ttk.Label(
                grid_container,
                text=header,
                font=('Helvetica', 10, 'bold'),
                style='TLabel',
                width=width,
                anchor='w'
            ).grid(row=0, column=i, padx=(5, 10), pady=5, sticky='w')

        entries = []
        distance_entry = None

        for i in range(4):
            width = column_widths['description'] if i == 2 else column_widths['amount']
            if i == 1:
                entry = ttk.Entry(grid_container, width=width)
                distance_entry = entry
            elif i == 2:
                entry = self.create_exercise_combobox(grid_container, distance_entry)
                entry.config(width=width)
            else:
                entry = ttk.Entry(grid_container, width=width)
            entry.grid(row=1, column=i, padx=2, pady=2, sticky='ew')
            entry.config(width=width)
            entries.append(entry)

        exercises_frame = tk.Frame(grid_container, bg=self.colors['bg_primary'])
        exercises_frame.grid(row=2, column=0, columnspan=5, sticky='ew', pady=5)

        button_frame = tk.Frame(grid_container, bg=self.colors['bg_primary'])
        button_frame.grid(row=3, column=0, columnspan=5, sticky='w', pady=5)

        section_data = {
            'frame': section,
            'entries': entries,
            'exercises_frame': exercises_frame,
            'exercises': []
        }

        ttk.Button(
            button_frame,
            text="Add Exercise",
            command=lambda sd=section_data: self.add_exercise(sd['frame'], sd['entries'], sd['exercises_frame']),
            padding=10
        ).pack(side=tk.LEFT, padx=5)

        ttk.Button(
            button_frame,
            text="Remove Section",
            command=lambda sd=section_data: self.remove_section(sd),
            padding=10
        ).pack(side=tk.LEFT, padx=5)

        section_total_label = ttk.Label(
            button_frame,
            text="Section Total: 0m",
            font=('Helvetica', 10, 'bold'),
            background=self.colors['bg_primary'],
            foreground='#2c3e50'
        )
        section_total_label.pack(side=tk.RIGHT, padx=5)
        section_data['total_label'] = section_total_label

        self.sections.append(section_data)

        self.canvas.update_idletasks()
        bbox = self.canvas.bbox("all")
        if bbox:
            self.canvas.configure(scrollregion=bbox)
        self.canvas.yview_moveto(1.0)

    def remove_section(self, section_data):
        if len(self.sections) <= 1:
            messagebox.showwarning("Cannot Remove", "At least one section is required")
            return
        section_data['frame'].destroy()
        self.sections.remove(section_data)
        self._renumber_sections()
        self.update_totals()

    def _renumber_sections(self):
        for i, section in enumerate(self.sections, 1):
            section['frame'].config(text=f"Section {i}")
        self.section_count = len(self.sections)

    def move_exercise(self, section_data, exercise_data, direction):
        exercises = section_data['exercises']
        current_index = exercises.index(exercise_data)

        if direction == 'up' and current_index > 0:
            new_index = current_index - 1
        elif direction == 'down' and current_index < len(exercises) - 1:
            new_index = current_index + 1
        else:
            return

        exercises[current_index], exercises[new_index] = exercises[new_index], exercises[current_index]
        self.refresh_exercises_display(section_data)

    def refresh_exercises_display(self, section_data):
        for exercise in section_data['exercises']:
            exercise['frame'].pack_forget()
        for exercise in section_data['exercises']:
            exercise['frame'].pack(fill=tk.X, pady=2, padx=2)
        self.canvas.update_idletasks()
        bbox = self.canvas.bbox("all")
        if bbox:
            self.canvas.configure(scrollregion=bbox)
        self.update_totals()

    def add_exercise(self, section_frame, entries, exercises_frame, existing_exercise=None):
        if existing_exercise:
            amount = existing_exercise['amount']
            distance = existing_exercise['distance']
            description = existing_exercise['description']
            rest_time = existing_exercise['rest_time']
        else:
            amount = entries[0].get().strip()
            distance = entries[1].get().strip()
            description = entries[2].get()
            rest_time = entries[3].get().strip()

        if not amount or not distance or not description or not rest_time:
            messagebox.showwarning("Input Error", "All fields are required")
            return

        section_data = next((s for s in self.sections if s['frame'] == section_frame), None)
        if section_data is None:
            return

        exercise_frame = tk.Frame(exercises_frame, bg=self.colors['bg_secondary'])
        exercise_frame.pack(fill=tk.X, pady=2)

        exercise_label = ttk.Label(
            exercise_frame,
            text=f"{amount} x {distance} {description} (Rest: {rest_time})",
            background=self.colors['bg_secondary'],
            foreground=self.colors['text_primary']
        )
        exercise_label.pack(side=tk.LEFT, padx=5)

        # exercise_data defined after buttons so closures capture the final dict
        exercise_data = {
            'frame': exercise_frame,
            'amount': amount,
            'distance': distance,
            'description': description,
            'rest_time': rest_time
        }

        ttk.Button(
            exercise_frame,
            text=self.symbols['up'],
            width=1,
            style='Small.TButton',
            command=lambda ed=exercise_data: self.move_exercise(section_data, ed, 'up')
        ).pack(side=tk.RIGHT, padx=1)

        ttk.Button(
            exercise_frame,
            text=self.symbols['down'],
            width=1,
            style='Small.TButton',
            command=lambda ed=exercise_data: self.move_exercise(section_data, ed, 'down')
        ).pack(side=tk.RIGHT, padx=1)

        ttk.Button(
            exercise_frame,
            text="×",
            width=1,
            style='Small.TButton',
            command=lambda ed=exercise_data: self.remove_exercise(section_data, ed)
        ).pack(side=tk.RIGHT, padx=1)

        section_data['exercises'].append(exercise_data)

        if not existing_exercise:
            self.update_exercise_usage(description, distance)
            for entry in entries:
                entry.delete(0, tk.END)

        self.update_totals()

    def remove_exercise(self, section_data, exercise_data):
        exercise_data['frame'].destroy()
        section_data['exercises'].remove(exercise_data)
        self.update_totals()

    def update_totals(self):
        for section_data in self.sections:
            section_data['total_label'].config(text=f"Section Total: {section_total(section_data['exercises'])}m")
        total_distance = plan_total(sd['exercises'] for sd in self.sections)
        self.total_distance_label.config(text=f"Total Distance: {total_distance}m")

    def export_plan(self):
        sections = [sd['exercises'] for sd in self.sections]
        if not any(sections):
            messagebox.showwarning("Export Error", "No exercises to export")
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Export Plan")
        dialog.transient(self.root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)
        frame.columnconfigure(1, weight=1)

        entries = {}
        for row, (key, label, default) in enumerate([
            ('title', 'Title', self.root.title().split(' - ', 1)[1] if ' - ' in self.root.title() else 'Training Plan'),
            ('coach', 'Coach', self.db.get_setting('export_coach')),
            ('group', 'Group / swimmer', self.db.get_setting('export_group')),
            ('date', 'Date', today()),
            ('pool', 'Pool', self.db.get_setting('export_pool')),
        ]):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky='w', pady=4, padx=(0, 10))
            entry = ttk.Entry(frame, width=40)
            entry.insert(0, default)
            entry.grid(row=row, column=1, sticky='ew', pady=4)
            entries[key] = entry

        ttk.Label(frame, text="Notes").grid(row=5, column=0, sticky='nw', pady=4, padx=(0, 10))
        notes_text = tk.Text(frame, height=4, width=40)
        notes_text.grid(row=5, column=1, sticky='ew', pady=4)

        formats = [f for f in FORMATS if f != 'PDF' or PDF_AVAILABLE]
        saved_format = self.db.get_setting('export_format', 'HTML')
        format_var = tk.StringVar(value=saved_format if saved_format in formats else formats[0])
        ttk.Label(frame, text="Format").grid(row=6, column=0, sticky='w', pady=4, padx=(0, 10))
        ttk.Combobox(frame, textvariable=format_var, values=formats, state='readonly', width=12).grid(
            row=6, column=1, sticky='w', pady=4)

        def do_export():
            header = PlanHeader(
                title=entries['title'].get().strip() or 'Training Plan',
                coach=entries['coach'].get().strip(),
                group=entries['group'].get().strip(),
                date=entries['date'].get().strip(),
                pool=entries['pool'].get().strip(),
                notes=notes_text.get('1.0', tk.END).strip(),
            )
            fmt = format_var.get()
            ext = EXTENSIONS[fmt]
            file_path = asksaveasfilename(
                parent=dialog,
                initialfile=default_filename(header, fmt),
                defaultextension=ext,
                filetypes=[(f"{fmt} files", f"*{ext}"), ("All files", "*.*")],
            )
            if not file_path:
                return
            try:
                write_export(header, sections, fmt, file_path)
            except Exception as e:
                messagebox.showerror("Export Error", f"Could not export the plan: {e}", parent=dialog)
                print(f"Error exporting plan: {e}")
                return
            self.db.set_setting('export_coach', header.coach)
            self.db.set_setting('export_group', header.group)
            self.db.set_setting('export_pool', header.pool)
            self.db.set_setting('export_format', fmt)
            messagebox.showinfo("Success", "Training plan exported successfully!", parent=dialog)
            dialog.destroy()

        button_frame = ttk.Frame(frame)
        button_frame.grid(row=7, column=0, columnspan=2, sticky='w', pady=(15, 0))
        ttk.Button(button_frame, text="Export", command=do_export, padding=10).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=dialog.destroy, padding=10).pack(side=tk.LEFT, padx=5)

    def create_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        db_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Database", menu=db_menu)
        db_menu.add_command(label="Manage Exercises", command=self.show_exercise_manager)
        db_menu.add_command(label="Manage Categories", command=self.show_category_manager)

        template_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Templates", menu=template_menu)
        template_menu.add_command(label="New from Template...",
                                  command=lambda: self.load_training(templates_only=True))
        template_menu.add_command(label="Add Starter Templates", command=self.add_starter_templates)

    def add_starter_templates(self):
        added = self.db.add_starter_templates()
        if added:
            messagebox.showinfo("Templates", f"Added {added} starter template(s). "
                                             "Use New from Template to start a plan from one.")
        else:
            messagebox.showinfo("Templates", "The starter templates are already in your database.")

    def show_exercise_manager(self):
        manager_window = tk.Toplevel(self.root)
        manager_window.title("Exercise Manager")
        manager_window.geometry("600x400")

        container = tk.Frame(manager_window)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        list_frame = tk.Frame(container)
        list_frame.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)

        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        exercise_list = tk.Listbox(list_frame, yscrollcommand=scrollbar.set)
        exercise_list.pack(fill=tk.BOTH, expand=True)
        scrollbar.config(command=exercise_list.yview)

        edit_frame = tk.Frame(container)
        edit_frame.pack(fill=tk.BOTH, expand=True, side=tk.RIGHT, padx=(10, 0))

        tk.Label(edit_frame, text="Description:").pack(anchor='w')
        description_entry = tk.Entry(edit_frame)
        description_entry.pack(fill=tk.X)

        tk.Label(edit_frame, text="Category:").pack(anchor='w')
        category_var = tk.StringVar()
        category_dropdown = ttk.Combobox(edit_frame, textvariable=category_var)
        category_dropdown['values'] = list(self.categories.values())
        category_dropdown.pack(fill=tk.X)

        tk.Label(edit_frame, text="Default Distance:").pack(anchor='w')
        distance_entry = tk.Entry(edit_frame)
        distance_entry.pack(fill=tk.X)

        button_frame = tk.Frame(edit_frame)
        button_frame.pack(fill=tk.X, pady=10)

        def load_exercise():
            selection = exercise_list.curselection()
            if not selection:
                return
            exercise = exercise_list.get(selection[0])
            row = self.db.get_exercise(exercise)
            if not row:
                return
            desc, cat, dist = row
            description_entry.delete(0, tk.END)
            description_entry.insert(0, desc)
            category_var.set(cat if cat else '')
            distance_entry.delete(0, tk.END)
            if dist:
                distance_entry.insert(0, str(dist))

        def save_exercise():
            selection = exercise_list.curselection()
            old_desc = exercise_list.get(selection[0]) if selection else None
            new_desc = description_entry.get().strip()
            if not new_desc:
                messagebox.showwarning("Input Error", "Description is required")
                return
            category = category_var.get()
            distance_str = distance_entry.get().strip()
            try:
                distance = int(distance_str) if distance_str else 0
            except ValueError:
                messagebox.showerror("Error", "Distance must be a number")
                return

            self.db.save_exercise(old_desc, new_desc, category, distance)

            refresh_exercise_list()
            messagebox.showinfo("Success", "Exercise saved successfully!")

        def delete_exercise():
            selection = exercise_list.curselection()
            if not selection:
                return
            if messagebox.askyesno("Confirm Delete", "Are you sure you want to delete this exercise?"):
                self.db.delete_exercise(exercise_list.get(selection[0]))
                refresh_exercise_list()
                description_entry.delete(0, tk.END)
                category_dropdown.set('')
                distance_entry.delete(0, tk.END)

        def refresh_exercise_list():
            exercise_list.delete(0, tk.END)
            for desc in self.db.list_exercise_descriptions():
                exercise_list.insert(tk.END, desc)

        ttk.Button(button_frame, text="Save", command=save_exercise).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Delete", command=delete_exercise).pack(side=tk.LEFT, padx=5)
        exercise_list.bind('<<ListboxSelect>>', lambda e: load_exercise())
        refresh_exercise_list()

    def show_category_manager(self):
        manager_window = tk.Toplevel(self.root)
        manager_window.title("Category Manager")
        manager_window.geometry("400x300")

        container = tk.Frame(manager_window)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        list_frame = tk.Frame(container)
        list_frame.pack(fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        category_list = ttk.Treeview(list_frame, columns=('name',), show='headings', selectmode='browse')
        category_list.heading('name', text='Category')
        category_list.pack(fill=tk.BOTH, expand=True)

        input_frame = tk.Frame(container)
        input_frame.pack(fill=tk.X, pady=10)

        tk.Label(input_frame, text="New Category:").pack(side=tk.LEFT)
        category_entry = tk.Entry(input_frame)
        category_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        def add_category():
            name = category_entry.get().strip()
            if name:
                self.db.add_category(name)
                category_entry.delete(0, tk.END)
                refresh_category_list()
                self.categories = self.db.get_categories()

        def delete_category():
            selection = category_list.selection()
            if not selection:
                return
            category = category_list.item(selection[0])['values'][0]
            if messagebox.askyesno("Confirm Delete", "Are you sure you want to delete this category?"):
                self.db.delete_category(category)
                refresh_category_list()
                self.categories = self.db.get_categories()

        def refresh_category_list():
            category_list.delete(*category_list.get_children())
            for name in self.db.category_names():
                category_list.insert('', 'end', values=(name,))

        ttk.Button(container, text="Add", command=add_category).pack(side=tk.LEFT, padx=5)
        ttk.Button(container, text="Delete", command=delete_category).pack(side=tk.LEFT, padx=5)
        refresh_category_list()

    def _update_scrollbar_visibility(self):
        bbox = self.canvas.bbox("all")
        if not bbox:
            return
        self.canvas.configure(scrollregion=bbox)
        if bbox[3] > self.canvas.winfo_height():
            self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        else:
            self.scrollbar.pack_forget()

    def _on_mousewheel(self, event):
        if event.num == 5 or event.delta < 0:
            self.canvas.yview_scroll(1, "units")
        elif event.num == 4 or event.delta > 0:
            self.canvas.yview_scroll(-1, "units")

    def save_training(self):
        if not any(section['exercises'] for section in self.sections):
            messagebox.showwarning("Save Error", "No exercises to save")
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Save Training Plan")
        dialog.geometry("800x700")
        dialog.transient(self.root)
        dialog.grab_set()

        main_container = ttk.Frame(dialog, padding=20)
        main_container.pack(fill=tk.BOTH, expand=True)

        left_panel = ttk.Frame(main_container, style='TFrame')
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))

        name_frame = tk.Frame(left_panel)
        name_frame.pack(fill=tk.X, pady=(0, 10))
        tk.Label(name_frame, text="Training Name:").pack(anchor='w')
        name_entry = ttk.Entry(name_frame)
        name_entry.pack(fill=tk.X, pady=(5, 0))

        desc_frame = tk.Frame(left_panel)
        desc_frame.pack(fill=tk.X, pady=(0, 10))
        tk.Label(desc_frame, text="Description:").pack(anchor='w')
        description_text = tk.Text(desc_frame, height=4)
        description_text.pack(fill=tk.X, pady=(5, 0))

        category_frame = tk.Frame(left_panel)
        category_frame.pack(fill=tk.X, pady=(0, 10))
        tk.Label(category_frame, text="Category:").pack(anchor='w')
        category_var = tk.StringVar()
        category_dropdown = ttk.Combobox(category_frame, textvariable=category_var, state='readonly')
        category_dropdown.pack(fill=tk.X, pady=(5, 0))

        category_dropdown['values'] = self.db.training_category_names()

        tags_frame = tk.Frame(left_panel)
        tags_frame.pack(fill=tk.X, pady=(0, 10))
        tk.Label(tags_frame, text="Tags (comma-separated):").pack(anchor='w')
        tags_entry = tk.Entry(tags_frame)
        tags_entry.pack(fill=tk.X, pady=(5, 0))

        favorite_var = tk.BooleanVar()
        tk.Checkbutton(left_panel, text="Add to Favorites", variable=favorite_var).pack(anchor='w', pady=(0, 5))

        template_var = tk.BooleanVar()
        tk.Checkbutton(left_panel, text="Save as template (start new plans from it)",
                       variable=template_var).pack(anchor='w', pady=(0, 20))

        right_panel = ttk.Frame(main_container, style='TFrame')
        right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        tk.Label(
            right_panel,
            text="Training Plan Preview",
            font=('Helvetica', 12, 'bold'),
            bg=self.colors['bg_secondary'],
            fg=self.colors['text_primary']
        ).pack(pady=10)

        preview_text = tk.Text(
            right_panel,
            wrap=tk.WORD,
            font=('Helvetica', 10),
            bg=self.colors['bg_secondary'],
            fg=self.colors['text_primary'],
            height=20
        )
        preview_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        def update_preview(*args):
            preview_text.delete('1.0', tk.END)
            name = name_entry.get().strip()
            description = description_text.get("1.0", tk.END).strip()
            if name:
                preview_text.insert(tk.END, f"Name: {name}\n\n")
            if description:
                preview_text.insert(tk.END, f"Description: {description}\n\n")
            category = category_var.get()
            tags = tags_entry.get().strip()
            if category:
                preview_text.insert(tk.END, f"Category: {category}\n")
            if tags:
                preview_text.insert(tk.END, f"Tags: {tags}\n")
            if category or tags:
                preview_text.insert(tk.END, "\n")

            total_distance = 0
            for i, section in enumerate(self.sections, 1):
                if not section['exercises']:
                    continue
                preview_text.insert(tk.END, f"Section {i}:\n")
                for exercise in section['exercises']:
                    if exercise_total(exercise) is not None:
                        preview_text.insert(tk.END, f"  {format_exercise(exercise)}\n")
                sec_total = section_total(section['exercises'])
                preview_text.insert(tk.END, f"  Section Total: {sec_total}m\n\n")
                total_distance += sec_total
            preview_text.insert(tk.END, f"Total Distance: {total_distance}m")

        name_entry.bind('<KeyRelease>', update_preview)
        description_text.bind('<KeyRelease>', update_preview)
        category_dropdown.bind('<<ComboboxSelected>>', update_preview)
        tags_entry.bind('<KeyRelease>', update_preview)

        def do_save():
            name = name_entry.get().strip()
            if not name:
                messagebox.showwarning("Input Error", "Please enter a training name")
                return

            description = description_text.get("1.0", tk.END).strip()
            category = category_var.get()
            tags = [tag.strip() for tag in tags_entry.get().split(',') if tag.strip()]
            favorite = favorite_var.get()
            is_template = template_var.get()

            try:
                training_data, total_distance = serialize_plan(sec['exercises'] for sec in self.sections)
                self.db.save_training(name, description, training_data, total_distance,
                                      favorite=favorite, category=category or None, tags=tags,
                                      is_template=is_template)

                messagebox.showinfo("Success", "Training plan saved successfully!")
                dialog.destroy()

            except Exception as e:
                messagebox.showerror("Error", f"Failed to save training plan: {str(e)}")
                print(f"Error saving training: {e}")

        button_frame = ttk.Frame(dialog)
        button_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=20, pady=20)
        ttk.Button(button_frame, text="Save", command=do_save, padding=10).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=dialog.destroy, padding=10).pack(side=tk.LEFT, padx=5)

        update_preview()

    def load_training(self, templates_only=False):
        dialog = tk.Toplevel(self.root)
        dialog.title("New from Template" if templates_only else "Load Training")
        dialog.geometry("1000x600")
        dialog.configure(bg='white')

        main_container = ttk.Frame(dialog, padding=20)
        main_container.pack(fill=tk.BOTH, expand=True)

        def refresh_training_list(*args):
            try:
                for item in training_list.get_children():
                    training_list.delete(item)

                search_text = search_var.get().strip()
                if search_text.lower() == "search trainings...":
                    search_text = ""

                rating_filter = rating_var.get()
                if rating_filter == "All":
                    rating = RATING_ALL
                elif rating_filter == "Unrated":
                    rating = RATING_UNRATED
                else:
                    rating = int(rating_filter[0])

                trainings = self.db.list_trainings(
                    search=search_text,
                    favorites_only=favorites_var.get(),
                    templates=True if templates_var.get() else None,
                    rating=rating,
                    sort=sort_var.get(),
                )

                for t in trainings:
                    distance = t['total_distance']
                    training_list.insert('', 'end', values=(
                        t['name'],
                        f"{distance/1000:.1f}km" if distance else "N/A",
                        f"{t['rating']}★" if t['rating'] else "Unrated",
                        "★" if t['favorite'] else "",
                        "T" if t['is_template'] else ""
                    ), tags=(str(t['id']),))

            except Exception as e:
                print(f"Error refreshing list: {e}")

        def update_details(event):
            selection = training_list.selection()
            if not selection:
                return
            try:
                training_id = int(training_list.item(selection[0])['tags'][0])
                details = self.db.get_training_details(training_id)
                if not details:
                    return

                distance = details['total_distance']
                rating = details['rating']
                name_label.config(text=details['name'])
                desc_label.config(text=details['description'] or "")
                distance_label.config(text=f"Total Distance: {distance/1000:.1f}km" if distance else "Total Distance: N/A")
                rating_label.config(text=f"Rating: {rating}★" if rating else "Rating: Unrated")
                usage_label.config(text=f"Used: {details['usage_count']} times")

                for i, btn in enumerate(rating_buttons):
                    btn.config(style='Accent.TButton' if rating and i < rating else 'TButton')

                comments_list.config(state='normal')
                comments_list.delete('1.0', tk.END)
                if details['comments']:
                    for comment, created_at in details['comments']:
                        comments_list.insert(tk.END, f"[{created_at[:10]}] {comment}\n\n")
                else:
                    comments_list.insert(tk.END, "No comments yet")
                comments_list.config(state='disabled')

                comment_entry.delete(0, tk.END)
                comment_entry.config(state='normal')
                add_comment_btn.config(state='normal')
                self.current_training_id = training_id

            except Exception as e:
                print(f"Error updating details: {e}")

        def rate_training(rating):
            selection = training_list.selection()
            if not selection:
                return
            try:
                training_id = int(training_list.item(selection[0])['tags'][0])
                self.db.set_rating(training_id, rating)
                update_details(None)
                refresh_training_list()
            except Exception as e:
                print(f"Error rating training: {e}")

        def toggle_favorite():
            selection = training_list.selection()
            if not selection:
                return
            try:
                training_id = int(training_list.item(selection[0])['tags'][0])
                self.db.toggle_favorite(training_id)
                refresh_training_list()
            except Exception as e:
                print(f"Error toggling favorite: {e}")

        def toggle_template():
            selection = training_list.selection()
            if not selection:
                return
            try:
                training_id = int(training_list.item(selection[0])['tags'][0])
                details = self.db.get_training_details(training_id)
                if details:
                    self.db.set_template(training_id, not details['is_template'])
                refresh_training_list()
            except Exception as e:
                print(f"Error toggling template: {e}")

        def add_comment():
            selection = training_list.selection()
            if not selection:
                return
            training_id = int(training_list.item(selection[0])['tags'][0])
            comment = comment_entry.get().strip()
            if not comment:
                return
            try:
                self.db.add_comment(training_id, comment)
                comment_entry.delete(0, tk.END)
                update_details(None)
            except Exception as e:
                print(f"Error adding comment: {e}")

        # Left panel
        left_panel = ttk.Frame(main_container, style='TFrame')
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10), pady=5)

        filter_frame = ttk.Frame(left_panel, style='TFrame')
        filter_frame.pack(fill=tk.X, pady=(0, 10), padx=5)

        search_var = tk.StringVar()
        search_entry = ttk.Entry(filter_frame, textvariable=search_var, width=24)
        search_entry.grid(row=0, column=0, padx=(0, 8), pady=4)
        search_entry.insert(0, "Search trainings...")
        search_entry.bind('<FocusIn>', lambda e: search_entry.delete(0, tk.END) if search_entry.get() == "Search trainings..." else None)
        search_entry.bind('<FocusOut>', lambda e: search_entry.insert(0, "Search trainings...") if not search_entry.get() else None)

        favorites_var = tk.BooleanVar()
        ttk.Checkbutton(filter_frame, text="Favorites", variable=favorites_var, command=refresh_training_list).grid(row=0, column=1, padx=(0, 8), pady=4)

        templates_var = tk.BooleanVar(value=templates_only)
        ttk.Checkbutton(filter_frame, text="Templates", variable=templates_var, command=refresh_training_list).grid(row=1, column=1, padx=(0, 8), pady=4)

        rating_var = tk.StringVar(value="All")
        rating_dropdown = ttk.Combobox(filter_frame, textvariable=rating_var,
                                       values=["All", "5★", "4★", "3★", "2★", "1★", "Unrated"],
                                       state="readonly", width=8)
        rating_dropdown.grid(row=0, column=2, padx=(0, 8), pady=4)
        rating_dropdown.bind('<<ComboboxSelected>>', lambda e: refresh_training_list())

        sort_var = tk.StringVar(value="Name")
        sort_dropdown = ttk.Combobox(filter_frame, textvariable=sort_var,
                                     values=["Name", "Date", "Distance", "Rating"],
                                     state="readonly", width=10)
        sort_dropdown.grid(row=0, column=3, padx=(0, 8), pady=4)
        sort_dropdown.bind('<<ComboboxSelected>>', lambda e: refresh_training_list())

        training_list = ttk.Treeview(
            left_panel,
            columns=("name", "distance", "rating", "fav", "tpl"),
            show="headings"
        )
        training_list.heading("name", text="Name")
        training_list.heading("distance", text="Distance")
        training_list.heading("rating", text="Rating")
        training_list.heading("fav", text="Fav")
        training_list.heading("tpl", text="Tpl")
        training_list.column("name", width=200)
        training_list.column("distance", width=90)
        training_list.column("rating", width=80)
        training_list.column("fav", width=40)
        training_list.column("tpl", width=40)
        training_list.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        load_btn = ttk.Button(left_panel, text="Load Selected", command=lambda: on_load_selected())
        load_btn.pack(anchor='w', padx=5, pady=(0, 5))

        # Right panel
        right_panel = ttk.Frame(main_container, style='TFrame')
        right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, pady=5)

        details_frame = ttk.Frame(right_panel, style='TFrame')
        details_frame.pack(fill=tk.X, pady=(10, 20), padx=20)

        name_label = ttk.Label(details_frame, text="Select a training to view details", style='Details.TLabel')
        name_label.pack(anchor='w', pady=(0, 5))

        desc_label = ttk.Label(details_frame, text="", style='Details.TLabel', wraplength=400)
        desc_label.pack(anchor='w', pady=(0, 5))

        stats_frame = ttk.Frame(details_frame, style='TFrame')
        stats_frame.pack(fill=tk.X, pady=(0, 5))

        distance_label = ttk.Label(stats_frame, text="", style='Details.TLabel')
        distance_label.pack(side=tk.LEFT, padx=(0, 20))

        rating_label = ttk.Label(stats_frame, text="", style='Details.TLabel')
        rating_label.pack(side=tk.LEFT, padx=(0, 20))

        usage_label = ttk.Label(stats_frame, text="", style='Details.TLabel')
        usage_label.pack(side=tk.LEFT)

        rating_input_frame = ttk.Frame(details_frame, style='TFrame')
        rating_input_frame.pack(fill=tk.X, pady=(10, 0))

        ttk.Label(rating_input_frame, text="Rate this training:", style='Details.TLabel').pack(side=tk.LEFT, padx=(0, 10))

        rating_buttons = []
        for i in range(5):
            btn = ttk.Button(rating_input_frame, text="★", width=2, command=lambda x=i+1: rate_training(x))
            btn.pack(side=tk.LEFT, padx=1)
            rating_buttons.append(btn)

        ttk.Button(rating_input_frame, text="☆ Favorite", command=toggle_favorite).pack(side=tk.LEFT, padx=(10, 0))
        ttk.Button(rating_input_frame, text="Template on/off", command=toggle_template).pack(side=tk.LEFT, padx=(10, 0))

        comments_frame = ttk.Frame(right_panel, style='TFrame')
        comments_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(comments_frame, text="Comments", style='Details.TLabel').pack(anchor='w', pady=(0, 10))

        comments_list = tk.Text(
            comments_frame,
            wrap=tk.WORD,
            height=10,
            bg=self.colors['bg_secondary'],
            relief=tk.FLAT,
            padx=10,
            pady=10
        )
        comments_list.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        comments_list.config(state=tk.DISABLED)

        add_comment_frame = ttk.Frame(comments_frame, style='TFrame')
        add_comment_frame.pack(fill=tk.X, pady=(0, 10))

        comment_entry = ttk.Entry(add_comment_frame, width=40)
        comment_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
        comment_entry.config(state='disabled')

        add_comment_btn = ttk.Button(add_comment_frame, text="Add Comment", command=add_comment, state='disabled')
        add_comment_btn.pack(side=tk.RIGHT)

        training_list.bind('<<TreeviewSelect>>', update_details)
        search_var.trace('w', refresh_training_list)

        def on_load_selected(event=None):
            selection = training_list.selection()
            if selection:
                training_id = int(training_list.item(selection[0])['tags'][0])
                self.load_selected_training(training_id, dialog)

        training_list.bind('<Double-1>', on_load_selected)
        training_list.bind('<Return>', on_load_selected)

        refresh_training_list()

    def load_selected_training(self, training_id: int, dialog: tk.Toplevel):
        try:
            saved = self.db.get_training(training_id)
            if not saved:
                messagebox.showerror("Error", "Training not found")
                return

            name, sections_data = saved

            # Clear existing sections
            for section in self.sections:
                section['frame'].destroy()
            self.sections.clear()
            self.section_count = 0

            # Rebuild sections from saved data
            for saved_section in sections_data:
                self.add_section()
                current_section = self.sections[-1]
                for exercise in saved_section.get('exercises', []):
                    self.add_exercise(
                        current_section['frame'],
                        current_section['entries'],
                        current_section['exercises_frame'],
                        existing_exercise=exercise
                    )

            if not self.sections:
                self.add_section()

            details = self.db.get_training_details(training_id)
            from_template = bool(details and details['is_template'])

            self.db.mark_training_used(training_id)

            # A template is a starting point: saving afterwards creates a new plan
            self.current_training_id = None if from_template else training_id
            self.update_totals()
            suffix = " (from template)" if from_template else ""
            self.root.title(f"Swim Training Planner v{self.VERSION} - {name}{suffix}")
            dialog.destroy()

        except Exception as e:
            messagebox.showerror("Error", f"Failed to load training: {str(e)}")
            print(f"Error loading training: {e}")


if __name__ == "__main__":
    root = tk.Tk()
    app = SwimTrainingPlanner(root)
    root.mainloop()
