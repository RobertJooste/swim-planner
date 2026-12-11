# Swim Planner Development Roadmap

## Phase 1: Core Training Management

### 1.1 Training Plan Management
- [x] Save training plans to database
- [x] Load saved plans for quick reuse (double-click / Enter / button)
- [x] Favourite marking for quick access
- [x] Comments/notes for each plan (timestamped)
- [x] Categorise plans (Endurance, Speed, Recovery, etc.)
- [x] Tags for easy categorisation
- [x] Plan search and filtering (by name, favourite, rating)
- [x] Sort plans by name, date, distance, rating
- [x] Star rating (1–5) for plans
- [x] Usage count tracking
- [ ] Template system for common workout patterns
- [ ] Rating-based recommendations

### 1.2 Exercise Management
- [x] Exercise autocomplete with usage-based ranking
- [x] Default distance auto-fill on selection
- [x] Exercise categories (stroke types, drills, etc.)
- [x] Exercise CRUD (add, edit, delete via Database menu)
- [x] Up/down reordering of exercises within a section
- [x] Remove individual exercises (× button)
- [x] Remove sections (with renumbering)
- [ ] Exercise difficulty levels
- [ ] Target heart rate zones
- [ ] Energy system tags (aerobic/anaerobic)
- [ ] Video links for technique reference
- [ ] Alternative exercise suggestions

## Phase 2: User & Group Management
- [ ] Coach/swimmer accounts
- [ ] Authentication (login, password, session)
- [ ] Role-based access control
- [ ] Swim groups (age/performance-based)
- [ ] Group attendance tracking

## Phase 3: Training Analysis & Statistics
- [ ] Distance per stroke type
- [ ] Training frequency tracking
- [ ] Performance trends and progress charts
- [ ] Training load calculation
- [ ] Personal best times

## Phase 4: Export & Sharing
- [x] Export to Excel (.xlsx) and CSV
- [ ] Export to PDF / HTML
- [ ] Customisable export header (coach name, date, group, etc.)
- [ ] Print preview
- [ ] Share plans between coaches

## Phase 5: Calendar & Scheduling
- [ ] Schedule training sessions
- [ ] Google Calendar integration
- [ ] Season planning view
- [ ] Recurring workout patterns

## Phase 6: Mobile & Integration
- [ ] Mobile-optimised interface
- [ ] Rest period timer
- [ ] Offline access to saved plans

## Phase 7: UI/UX Improvements
- [x] Section and total distance auto-totals
- [x] Autocomplete exercise suggestions
- [x] Search, filter, sort in Load dialog
- [x] Favourite / rating / comment system
- [ ] Dark mode
- [ ] Collapsible sections
- [ ] Keyboard shortcuts
- [ ] Drag-and-drop reordering

## Phase 8: AI & Automation
- [ ] Auto-generate training plans by target distance and swimmer level
- [ ] Smart exercise selection (stroke balance, rest periods, intensity)
- [ ] Training recommendations based on history

## Technical
- [x] SQLite database with automatic schema migration
- [x] Shared `parse_distance()` helper (removed duplicate parsing)
- [x] Fixed `load_selected_training()` (was missing — load dialog was non-functional)
- [x] Fixed `delete_category()` (Treeview value extraction bug)
- [x] Fixed `add_comment()` (comment panel now refreshes after adding)
- [x] Fixed `_update_scrollbar_visibility()` (crash on empty canvas)
- [x] Fixed schema mismatch between `_create_tables()` and `save_training()`/`load_training()`
- [x] Fixed exercise button closures (late-binding landmine)
- [x] Separate data layer (`database.py`) and pure plan logic (`plan_logic.py`); UI in `main.py` has no SQL (MVC proper still open)
- [x] Centralised DB connection manager (`Database.connect()`: commit/rollback/close)
- [x] Test suite for the data layer and plan logic (41 tests, pytest)
- [ ] UI tests / broader coverage
- [ ] Type hints throughout
- [x] Restored exercise usage tracking (autocomplete ranking had stopped updating)
