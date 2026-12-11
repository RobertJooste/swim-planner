"""SQLite data layer for the Swim Training Planner.

All SQL lives here. The UI (main.py) only talks to the `Database` class and gets
back plain Python values (lists, dicts, tuples), so this module has no Tkinter
dependency and can be tested with a temporary database.

Connections: every operation goes through `Database.connect()`, a context manager
that commits on success, rolls back on error and always closes the connection
(`with sqlite3.connect(...)` alone does not close it).

The database file defaults to ~/.swim_planner/exercises.db; set the environment
variable SWIM_PLANNER_DB to use another file (tests, experiments).
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional, Sequence

from plan_logic import serialize_plan
from starter_templates import STARTER_TEMPLATES, as_exercises

ENV_VAR = 'SWIM_PLANNER_DB'

DEFAULT_EXERCISE_CATEGORIES = [
    'Freestyle', 'Backstroke', 'Breaststroke', 'Butterfly', 'Medley',
    'Drill', 'Kick', 'Sprint', 'Endurance', 'Warm-up', 'Cool-down',
]
DEFAULT_TRAINING_CATEGORIES = [
    'Endurance', 'Speed', 'Technique', 'Recovery', 'Competition Prep', 'General Fitness',
]

# Whitelist for the Load dialog: UI label -> ORDER BY clause (never built from user input).
SORT_ORDERS = {
    'Name': 't.name',
    'Date': 't.id DESC',
    'Distance': 't.total_distance DESC',
    'Rating': 't.rating DESC',
}

# rating filter values for list_trainings
RATING_ALL = None
RATING_UNRATED = 0


def default_db_path() -> Path:
    env = os.environ.get(ENV_VAR)
    if env:
        return Path(env).expanduser()
    return Path.home() / '.swim_planner' / 'exercises.db'


class Database:
    def __init__(self, path: str | os.PathLike | None = None):
        self.path = Path(path).expanduser() if path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    # ------------------------------------------------------------------ connection

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------ schema

    def init_schema(self) -> None:
        """Create tables and migrate older databases in place (safe to call repeatedly)."""
        with self.connect() as conn:
            cur = conn.cursor()

            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='exercises'")
            if cur.fetchone():
                columns = self._columns(cur, 'exercises')
                if 'category_id' not in columns or 'default_distance' not in columns:
                    # Old exercises schema: rebuild the table, keep description/usage/last_used.
                    cur.execute("SELECT description, usage_count, last_used FROM exercises")
                    old_rows = cur.fetchall()
                    cur.execute("DROP TABLE IF EXISTS exercises")
                    self._create_tables(cur)
                    cur.executemany(
                        'INSERT INTO exercises (description, usage_count, last_used, category_id, default_distance) '
                        'VALUES (?, ?, ?, NULL, 0)',
                        old_rows,
                    )
            self._create_tables(cur)

            # Columns added to saved_trainings after the first release.
            existing = self._columns(cur, 'saved_trainings')
            for col, definition in (
                ('rating', 'INTEGER'),
                ('usage_count', 'INTEGER DEFAULT 0'),
                ('category_id', 'INTEGER'),
                ('is_template', 'INTEGER DEFAULT 0'),
            ):
                if col not in existing:
                    cur.execute(f"ALTER TABLE saved_trainings ADD COLUMN {col} {definition}")

    @staticmethod
    def _columns(cur: sqlite3.Cursor, table: str) -> set[str]:
        cur.execute(f"PRAGMA table_info({table})")
        return {row[1] for row in cur.fetchall()}

    @staticmethod
    def _create_tables(cur: sqlite3.Cursor) -> None:
        cur.execute('''
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE
            )
        ''')
        cur.execute('''
            CREATE TABLE IF NOT EXISTS exercises (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                description TEXT UNIQUE,
                category_id INTEGER,
                default_distance INTEGER DEFAULT 0,
                usage_count INTEGER DEFAULT 0,
                last_used TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (category_id) REFERENCES categories(id)
            )
        ''')
        cur.execute('''
            CREATE TABLE IF NOT EXISTS saved_trainings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_modified TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                total_distance INTEGER,
                training_data TEXT NOT NULL,
                favorite BOOLEAN DEFAULT 0,
                rating INTEGER,
                usage_count INTEGER DEFAULT 0,
                category_id INTEGER,
                is_template INTEGER DEFAULT 0
            )
        ''')
        cur.execute('''
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        ''')
        cur.execute('''
            CREATE TABLE IF NOT EXISTS training_categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE
            )
        ''')
        cur.execute('''
            CREATE TABLE IF NOT EXISTS training_tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE
            )
        ''')
        cur.execute('''
            CREATE TABLE IF NOT EXISTS training_tag_relations (
                training_id INTEGER,
                tag_id INTEGER,
                PRIMARY KEY (training_id, tag_id),
                FOREIGN KEY (training_id) REFERENCES saved_trainings(id),
                FOREIGN KEY (tag_id) REFERENCES training_tags(id)
            )
        ''')
        cur.execute('''
            CREATE TABLE IF NOT EXISTS training_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                training_id INTEGER NOT NULL,
                comment TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (training_id) REFERENCES saved_trainings(id)
            )
        ''')
        cur.executemany('INSERT OR IGNORE INTO categories (name) VALUES (?)',
                        [(c,) for c in DEFAULT_EXERCISE_CATEGORIES])
        cur.executemany('INSERT OR IGNORE INTO training_categories (name) VALUES (?)',
                        [(c,) for c in DEFAULT_TRAINING_CATEGORIES])

    # ------------------------------------------------------------------ exercise categories

    def get_categories(self) -> dict[int, str]:
        """Exercise categories as {id: name}, ordered by name."""
        with self.connect() as conn:
            rows = conn.execute('SELECT id, name FROM categories ORDER BY name').fetchall()
        return dict(rows)

    def category_names(self) -> list[str]:
        with self.connect() as conn:
            return [r[0] for r in conn.execute('SELECT name FROM categories ORDER BY name')]

    def add_category(self, name: str) -> None:
        name = name.strip()
        if not name:
            return
        with self.connect() as conn:
            conn.execute('INSERT OR IGNORE INTO categories (name) VALUES (?)', (name,))

    def delete_category(self, name: str) -> None:
        """Delete a category; exercises that used it are kept, without a category."""
        with self.connect() as conn:
            conn.execute(
                'UPDATE exercises SET category_id = NULL '
                'WHERE category_id = (SELECT id FROM categories WHERE name = ?)', (name,))
            conn.execute('DELETE FROM categories WHERE name = ?', (name,))

    def training_category_names(self) -> list[str]:
        with self.connect() as conn:
            return [r[0] for r in conn.execute('SELECT name FROM training_categories ORDER BY name')]

    # ------------------------------------------------------------------ exercises

    def exercise_suggestions(self, partial: str = '', limit: int = 10) -> list[tuple[str, Optional[str], int]]:
        """Exercises as (description, category or None, default_distance), most used first."""
        sql = '''
            SELECT e.description, c.name, COALESCE(e.default_distance, 0)
            FROM exercises e
            LEFT JOIN categories c ON e.category_id = c.id
        '''
        params: tuple = ()
        if partial:
            sql += ' WHERE LOWER(e.description) LIKE LOWER(?)'
            params = (f'%{partial}%',)
        sql += ' ORDER BY e.usage_count DESC, e.last_used DESC LIMIT ?'
        with self.connect() as conn:
            return conn.execute(sql, params + (limit,)).fetchall()

    def list_exercise_descriptions(self) -> list[str]:
        with self.connect() as conn:
            return [r[0] for r in conn.execute('SELECT description FROM exercises ORDER BY description')]

    def get_exercise(self, description: str) -> Optional[tuple[str, Optional[str], int]]:
        """(description, category or None, default_distance) or None."""
        with self.connect() as conn:
            return conn.execute(
                'SELECT e.description, c.name, COALESCE(e.default_distance, 0) '
                'FROM exercises e LEFT JOIN categories c ON e.category_id = c.id '
                'WHERE e.description = ?', (description,)).fetchone()

    def save_exercise(self, old_description: Optional[str], new_description: str,
                      category: Optional[str] = None, default_distance: int = 0) -> None:
        """Rename+update `old_description`, or insert/update `new_description` when there is no old one."""
        with self.connect() as conn:
            cat = conn.execute('SELECT id FROM categories WHERE name = ?', (category,)).fetchone()
            category_id = cat[0] if cat else None
            if old_description and old_description != new_description:
                conn.execute(
                    'UPDATE exercises SET description = ?, category_id = ?, default_distance = ? '
                    'WHERE description = ?',
                    (new_description, category_id, default_distance, old_description))
            else:
                conn.execute('''
                    INSERT INTO exercises (description, category_id, default_distance)
                    VALUES (?, ?, ?)
                    ON CONFLICT(description) DO UPDATE SET
                        category_id = excluded.category_id,
                        default_distance = excluded.default_distance
                ''', (new_description, category_id, default_distance))

    def delete_exercise(self, description: str) -> None:
        with self.connect() as conn:
            conn.execute('DELETE FROM exercises WHERE description = ?', (description,))

    @staticmethod
    def normalize_description(description: str) -> str:
        """'freestyle drill (Drill)' -> 'Freestyle Drill' (strip the '(category)' suffix, title-case)."""
        if '(' in description:
            description = description.split('(')[0]
        return description.strip().title()

    def record_exercise_usage(self, description: str, distance: Optional[int] = None) -> str:
        """Count one use of an exercise (creating it if new) and return its normalised name.

        With a distance, it also becomes the exercise's default distance.
        """
        description = self.normalize_description(description)
        if not description:
            return description
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id FROM categories WHERE name = ? OR ? LIKE name || '%'",
                (description, description)).fetchone()
            category_id = row[0] if row else None
            if distance is not None:
                conn.execute('''
                    INSERT INTO exercises (description, category_id, default_distance, usage_count)
                    VALUES (?, ?, ?, 1)
                    ON CONFLICT(description) DO UPDATE SET
                        usage_count = usage_count + 1,
                        last_used = CURRENT_TIMESTAMP,
                        default_distance = ?,
                        category_id = COALESCE(?, category_id)
                ''', (description, category_id, distance, distance, category_id))
            else:
                conn.execute('''
                    INSERT INTO exercises (description, category_id, usage_count)
                    VALUES (?, ?, 1)
                    ON CONFLICT(description) DO UPDATE SET
                        usage_count = usage_count + 1,
                        last_used = CURRENT_TIMESTAMP,
                        category_id = COALESCE(?, category_id)
                ''', (description, category_id, category_id))
        return description

    # ------------------------------------------------------------------ saved trainings

    def save_training(self, name: str, description: str, sections: Sequence[dict], total_distance: int,
                      favorite: bool = False, category: Optional[str] = None,
                      tags: Sequence[str] = (), is_template: bool = False) -> int:
        """Store a plan (sections = plan_logic.serialize_plan output) and return its id."""
        with self.connect() as conn:
            category_id = None
            if category:
                row = conn.execute('SELECT id FROM training_categories WHERE name = ?', (category,)).fetchone()
                category_id = row[0] if row else None
            cur = conn.execute(
                'INSERT INTO saved_trainings '
                '(name, description, total_distance, training_data, favorite, category_id, is_template) '
                'VALUES (?, ?, ?, ?, ?, ?, ?)',
                (name, description, total_distance, json.dumps(list(sections)), int(bool(favorite)),
                 category_id, int(bool(is_template))))
            training_id = cur.lastrowid
            for tag in dict.fromkeys(t.strip() for t in tags if t.strip()):
                conn.execute('INSERT OR IGNORE INTO training_tags (name) VALUES (?)', (tag,))
                tag_id = conn.execute('SELECT id FROM training_tags WHERE name = ?', (tag,)).fetchone()[0]
                conn.execute('INSERT OR IGNORE INTO training_tag_relations (training_id, tag_id) VALUES (?, ?)',
                             (training_id, tag_id))
        return training_id

    def list_trainings(self, search: str = '', favorites_only: bool = False,
                       rating: Optional[int] = RATING_ALL, sort: str = 'Name',
                       templates: Optional[bool] = None) -> list[dict]:
        """Saved plans for the Load dialog. rating: None = all, 0 = unrated, 1-5 = exact.

        templates: None = plans and templates, True = templates only, False = plain plans only.
        """
        sql = ('SELECT t.id, t.name, t.total_distance, t.rating, t.favorite, COALESCE(t.is_template, 0) '
               'FROM saved_trainings t WHERE 1=1')
        params: list = []
        if search:
            sql += ' AND LOWER(t.name) LIKE ?'
            params.append(f'%{search.lower()}%')
        if favorites_only:
            sql += ' AND t.favorite = 1'
        if templates is True:
            sql += ' AND COALESCE(t.is_template, 0) = 1'
        elif templates is False:
            sql += ' AND COALESCE(t.is_template, 0) = 0'
        if rating == RATING_UNRATED:
            sql += ' AND t.rating IS NULL'
        elif rating is not None:
            sql += ' AND t.rating = ?'
            params.append(int(rating))
        sql += ' ORDER BY ' + SORT_ORDERS.get(sort, SORT_ORDERS['Name'])
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [{'id': r[0], 'name': r[1], 'total_distance': r[2], 'rating': r[3], 'favorite': bool(r[4]),
                 'is_template': bool(r[5])} for r in rows]

    def get_training_details(self, training_id: int) -> Optional[dict]:
        """Name, description, distance, rating, usage and comments (newest first) for one plan."""
        with self.connect() as conn:
            row = conn.execute(
                'SELECT name, description, total_distance, rating, usage_count, favorite, COALESCE(is_template, 0) '
                'FROM saved_trainings WHERE id = ?', (training_id,)).fetchone()
            if not row:
                return None
            comments = conn.execute(
                'SELECT comment, created_at FROM training_comments WHERE training_id = ? '
                'ORDER BY created_at DESC, id DESC', (training_id,)).fetchall()
        return {'id': training_id, 'name': row[0], 'description': row[1], 'total_distance': row[2],
                'rating': row[3], 'usage_count': row[4] or 0, 'favorite': bool(row[5]),
                'is_template': bool(row[6]), 'comments': comments}

    def get_training(self, training_id: int) -> Optional[tuple[str, list[dict]]]:
        """(name, sections) as saved, or None."""
        with self.connect() as conn:
            row = conn.execute('SELECT name, training_data FROM saved_trainings WHERE id = ?',
                               (training_id,)).fetchone()
        if not row:
            return None
        return row[0], json.loads(row[1])

    def mark_training_used(self, training_id: int) -> None:
        with self.connect() as conn:
            conn.execute('UPDATE saved_trainings SET usage_count = COALESCE(usage_count, 0) + 1 WHERE id = ?',
                         (training_id,))

    def set_rating(self, training_id: int, rating: Optional[int]) -> None:
        if rating is not None and not 1 <= rating <= 5:
            raise ValueError('rating must be 1-5 or None')
        with self.connect() as conn:
            conn.execute('UPDATE saved_trainings SET rating = ? WHERE id = ?', (rating, training_id))

    def toggle_favorite(self, training_id: int) -> None:
        with self.connect() as conn:
            conn.execute('UPDATE saved_trainings SET favorite = NOT favorite WHERE id = ?', (training_id,))

    def add_comment(self, training_id: int, comment: str) -> None:
        comment = comment.strip()
        if not comment:
            return
        with self.connect() as conn:
            conn.execute('INSERT INTO training_comments (training_id, comment) VALUES (?, ?)',
                         (training_id, comment))

    def set_template(self, training_id: int, flag: bool) -> None:
        with self.connect() as conn:
            conn.execute('UPDATE saved_trainings SET is_template = ? WHERE id = ?', (int(bool(flag)), training_id))

    def add_starter_templates(self) -> int:
        """Add the built-in starter templates that do not exist yet; returns how many were added."""
        added = 0
        for name, category, sections in STARTER_TEMPLATES:
            with self.connect() as conn:
                exists = conn.execute(
                    'SELECT 1 FROM saved_trainings WHERE name = ? AND COALESCE(is_template, 0) = 1', (name,)
                ).fetchone()
            if exists:
                continue
            data, total = serialize_plan(as_exercises(s) for s in sections)
            self.save_training(name, 'Starter template', data, total, category=category, is_template=True)
            added += 1
        return added

    # ------------------------------------------------------------------ settings

    def get_setting(self, key: str, default: str = '') -> str:
        with self.connect() as conn:
            row = conn.execute('SELECT value FROM settings WHERE key = ?', (key,)).fetchone()
        return row[0] if row and row[0] is not None else default

    def set_setting(self, key: str, value: str) -> None:
        with self.connect() as conn:
            conn.execute('INSERT INTO settings (key, value) VALUES (?, ?) '
                         'ON CONFLICT(key) DO UPDATE SET value = excluded.value', (key, value))

    def get_tags(self, training_id: int) -> list[str]:
        with self.connect() as conn:
            return [r[0] for r in conn.execute(
                'SELECT g.name FROM training_tags g '
                'JOIN training_tag_relations r ON r.tag_id = g.id '
                'WHERE r.training_id = ? ORDER BY g.name', (training_id,))]
