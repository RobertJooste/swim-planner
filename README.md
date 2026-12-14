# Swim Training Planner

[![Ko-fi](https://img.shields.io/badge/Ko--fi-Support%20me-ff5e5b?logo=ko-fi&logoColor=white)](https://ko-fi.com/robertjooste)

A Python desktop application for swim coaches and trainers to build, save, and export structured training plans.

## Features

### Training Plans
- Build multi-section training plans (warm-up, main set, cool-down, etc.)
- Add, reorder (↑↓), and remove exercises within each section
- Add and remove sections with automatic renumbering
- Real-time distance totals per section and for the full plan
- Save plans to a local database with name, description, category, and tags
- Load saved plans — double-click or press Enter to restore a plan into the editor
- Mark plans as favourites and filter by them in the Load dialog
- Rate plans 1–5 stars and filter by rating
- Add comments/notes to saved plans (timestamped)
- Search and sort saved plans by name, date, distance, or rating

### Exercises
- Autocomplete suggestions based on your usage history (most-used shown first)
- Default distance auto-filled when selecting a known exercise
- Exercise database management: add, edit, delete exercises and assign categories
- Category management: create and delete exercise categories

### Export
- Export training plans to HTML (print-friendly), PDF (needs `fpdf2`), Excel (`.xlsx`) or tab-delimited (`.csv`)
- Customisable header: title, coach, group/swimmer, date, pool and notes (coach, group and pool are remembered)
- Sections, section totals, and grand total included in the export

## Requirements

- Python 3.8 or higher
- Tkinter (bundled with standard Python installs; on macOS: `brew install python-tk`)
- SQLite3 (bundled with Python)

## Installation

```bash
# Clone the repo
git clone <repo-url>
cd swim_planner

# Create and activate a virtual environment (recommended)
python3 -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Running

```bash
python main.py
```

## Project structure

| File | Purpose |
|---|---|
| `main.py` | Tkinter UI (`SwimTrainingPlanner`). Contains no SQL. |
| `database.py` | Data layer: schema creation/migration and every query, in one `Database` class. All access goes through `Database.connect()` (commit on success, rollback on error, always closes). |
| `plan_logic.py` | Pure helpers: parse distances/amounts, section and plan totals, serialising a plan for saving. No Tkinter, no database. |
| `tests/` | pytest suite for `database.py` and `plan_logic.py` (runs without a display). |

The database defaults to `~/.swim_planner/exercises.db`. Set `SWIM_PLANNER_DB=/path/to/file.db` to use another file (handy for experiments or tests).

## Tests

```bash
pip install -r requirements-test.txt
python -m pytest
```

## Usage

### Building a training plan

1. Click **Add New Section** to add a section (e.g. Warm-up, Main Set).
2. Fill in the four fields per exercise: **Amount**, **Distance**, **Description**, **Rest Time**.
   - Distance format: `200m`, `400m`, etc.
   - Amount format: `4`, `4x`, or just a number.
   - Use the description dropdown for suggestions from your exercise history.
3. Click **Add Exercise** to add it to the section.
4. Use **↑ / ↓** to reorder exercises, **×** to remove one.
5. Use **Remove Section** to delete an entire section (minimum 1 required).
6. Section and total distances update automatically.

### Saving a plan

Click **Save Training**. Fill in a name (required), optional description, category, and tags. Mark as favourite if needed. A preview updates live as you type.

### Loading a plan

Click **Load Training**. Use the search box, filters, and sort options to find a plan. Select it to see details and comments in the right panel. Double-click or click **Load Selected** to restore it into the editor.

### Managing exercises and categories

Go to **Database → Manage Exercises** or **Database → Manage Categories** to add, edit, or delete entries.

### Exporting

Click **Export Plan**, fill in the header details, pick a format (HTML, PDF, Excel, CSV) and choose where to save. PDF needs `pip install fpdf2` (already in `requirements.txt`).

### Templates
- Tick **Save as template** in the save dialog, or toggle **Template on/off** in the Load dialog.
- **New from Template** (toolbar or *Templates* menu) lists templates only; loading one starts a new plan, so saving never overwrites the template.
- *Templates → Add Starter Templates* adds four ready-made plans (Endurance, Sprint, Technique, Recovery); it is safe to run repeatedly.

## Data storage

The SQLite database is stored at `~/.swim_planner/exercises.db`. It is created automatically on first run.

### Database tables

| Table | Contents |
|---|---|
| `exercises` | Exercise library with usage stats and default distances |
| `categories` | Exercise categories (stroke types, drills, etc.) |
| `saved_trainings` | Saved training plans (JSON blob + metadata) |
| `training_categories` | Categories for training plans (Endurance, Speed, etc.) |
| `training_tags` | Tags that can be applied to plans |
| `training_tag_relations` | Many-to-many: plans ↔ tags |
| `training_comments` | Timestamped comments on saved plans |

Existing databases are migrated automatically on startup — no manual steps needed.
