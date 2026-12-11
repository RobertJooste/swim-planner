import sqlite3

import pytest

import database
from database import Database


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / 'test.db')


def sections(*totals):
    return [{'exercises': [{'amount': '1', 'distance': f'{t}m', 'description': 'x', 'rest_time': '10s'}],
             'total': t} for t in totals]


def add_plan(db, name='Plan', total=1000, **kw):
    return db.save_training(name, kw.pop('description', ''), sections(total), total, **kw)


# ---------------------------------------------------------------- connection / schema

def test_connect_commits_closes_and_rolls_back(db):
    with db.connect() as conn:
        conn.execute("INSERT INTO categories (name) VALUES ('Kept')")
    assert 'Kept' in db.category_names()

    with pytest.raises(RuntimeError):
        with db.connect() as conn:
            conn.execute("INSERT INTO categories (name) VALUES ('Lost')")
            raise RuntimeError('boom')
    assert 'Lost' not in db.category_names()

    with pytest.raises(sqlite3.ProgrammingError):   # connection really closed
        conn.execute('SELECT 1')


def test_schema_seeds_defaults_and_is_idempotent(tmp_path):
    path = tmp_path / 'a.db'
    first = Database(path)
    Database(path)                                   # second init must not duplicate or fail
    assert set(database.DEFAULT_EXERCISE_CATEGORIES) <= set(first.category_names())
    assert first.training_category_names() == sorted(database.DEFAULT_TRAINING_CATEGORIES)
    assert len(first.category_names()) == len(database.DEFAULT_EXERCISE_CATEGORIES)


def test_env_var_overrides_default_path(tmp_path, monkeypatch):
    monkeypatch.setenv(database.ENV_VAR, str(tmp_path / 'env.db'))
    assert Database().path == tmp_path / 'env.db'
    assert (tmp_path / 'env.db').exists()


def test_migrates_old_exercises_and_saved_trainings_schema(tmp_path):
    path = tmp_path / 'old.db'
    conn = sqlite3.connect(path)
    conn.executescript('''
        CREATE TABLE exercises (id INTEGER PRIMARY KEY, description TEXT UNIQUE,
                                usage_count INTEGER DEFAULT 0, last_used TIMESTAMP);
        INSERT INTO exercises (description, usage_count, last_used) VALUES ('Old Drill', 7, '2025-01-01 10:00:00');
        CREATE TABLE saved_trainings (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT,
            created_at TIMESTAMP, last_modified TIMESTAMP, total_distance INTEGER, training_data TEXT NOT NULL,
            favorite BOOLEAN DEFAULT 0);
        INSERT INTO saved_trainings (name, total_distance, training_data) VALUES ('Old plan', 800, '[]');
    ''')
    conn.close()

    db = Database(path)
    assert db.get_exercise('Old Drill') == ('Old Drill', None, 0)
    with db.connect() as c:
        usage = c.execute("SELECT usage_count FROM exercises WHERE description='Old Drill'").fetchone()[0]
    assert usage == 7
    (plan,) = db.list_trainings()                    # rating/usage_count/category_id columns were added
    assert plan['name'] == 'Old plan' and plan['rating'] is None
    db.set_rating(plan['id'], 4)
    db.mark_training_used(plan['id'])
    assert db.get_training_details(plan['id'])['usage_count'] == 1


# ---------------------------------------------------------------- exercise categories

def test_add_category_ignores_blank_and_duplicates(db):
    before = len(db.category_names())
    db.add_category('  ')
    db.add_category('Freestyle')
    db.add_category(' Pull ')
    assert len(db.category_names()) == before + 1 and 'Pull' in db.category_names()
    assert 'Pull' in db.get_categories().values()


def test_delete_category_keeps_exercises_without_category(db):
    db.add_category('Pull')
    db.save_exercise(None, 'Pull Buoy Set', 'Pull', 200)
    assert db.get_exercise('Pull Buoy Set')[1] == 'Pull'
    db.delete_category('Pull')
    assert 'Pull' not in db.category_names()
    assert db.get_exercise('Pull Buoy Set') == ('Pull Buoy Set', None, 200)


# ---------------------------------------------------------------- exercises

def test_record_usage_creates_counts_and_sets_default_distance(db):
    assert db.record_exercise_usage('kick set (Kick)', 100) == 'Kick Set'
    db.record_exercise_usage('Kick Set', 150)
    db.record_exercise_usage('Kick Set')                        # no distance: keeps the default
    with db.connect() as c:
        count, dist = c.execute("SELECT usage_count, default_distance FROM exercises WHERE description='Kick Set'").fetchone()
    assert (count, dist) == (3, 150)


def test_record_usage_assigns_matching_category(db):
    db.record_exercise_usage('freestyle drill', 50)
    assert db.get_exercise('Freestyle Drill')[1] == 'Freestyle'


def test_record_usage_blank_is_ignored(db):
    assert db.record_exercise_usage('   ') == ''
    assert db.list_exercise_descriptions() == []


def test_suggestions_ranked_by_usage_filtered_and_limited(db):
    for _ in range(3):
        db.record_exercise_usage('Sprint 25', 25)
    db.record_exercise_usage('Sprint 50', 50)
    db.record_exercise_usage('Easy Back', 200)
    ranked = [s[0] for s in db.exercise_suggestions()]
    assert ranked[0] == 'Sprint 25' and set(ranked) == {'Sprint 25', 'Sprint 50', 'Easy Back'}
    assert [s[0] for s in db.exercise_suggestions('SPRINT')] == ['Sprint 25', 'Sprint 50']
    assert len(db.exercise_suggestions(limit=2)) == 2
    assert db.exercise_suggestions('nothing like this') == []
    assert db.exercise_suggestions()[0] == ('Sprint 25', 'Sprint', 25)   # category matched by name prefix


def test_save_exercise_insert_update_rename_delete(db):
    db.save_exercise(None, 'Pull Set', 'Freestyle', 300)
    assert db.get_exercise('Pull Set') == ('Pull Set', 'Freestyle', 300)
    db.save_exercise('Pull Set', 'Pull Set', 'Kick', 400)       # same name: update
    assert db.get_exercise('Pull Set') == ('Pull Set', 'Kick', 400)
    db.save_exercise('Pull Set', 'Pull Buoy', None, 0)          # rename
    assert db.get_exercise('Pull Set') is None
    assert db.get_exercise('Pull Buoy') == ('Pull Buoy', None, 0)
    db.delete_exercise('Pull Buoy')
    assert db.list_exercise_descriptions() == []


# ---------------------------------------------------------------- saved trainings

def test_save_and_load_roundtrip_with_tags_and_category(db):
    data = sections(400, 600)
    tid = db.save_training('Morning', 'desc', data, 1000, favorite=True, category='Endurance',
                           tags=['long', ' long ', 'base', ''])
    assert db.get_training(tid) == ('Morning', data)
    assert db.get_tags(tid) == ['base', 'long']                 # duplicates/blank tags dropped
    details = db.get_training_details(tid)
    assert details['favorite'] is True and details['total_distance'] == 1000 and details['description'] == 'desc'


def test_unknown_ids_return_none(db):
    assert db.get_training(999) is None
    assert db.get_training_details(999) is None


def test_unknown_category_is_saved_without_category(db):
    tid = add_plan(db, category='Does Not Exist')
    assert db.get_training(tid) is not None


def test_list_trainings_search_and_favorites(db):
    add_plan(db, 'Sprint day', 800, favorite=True)
    add_plan(db, 'Long swim', 3000)
    assert [t['name'] for t in db.list_trainings(search='SPRINT')] == ['Sprint day']
    assert [t['name'] for t in db.list_trainings(favorites_only=True)] == ['Sprint day']
    assert db.list_trainings(search="%'; DROP TABLE saved_trainings; --") == []
    assert len(db.list_trainings()) == 2                         # table still there


def test_list_trainings_rating_filter(db):
    a, b, _ = add_plan(db, 'A'), add_plan(db, 'B'), add_plan(db, 'C')
    db.set_rating(a, 5)
    db.set_rating(b, 3)
    names = lambda **kw: [t['name'] for t in db.list_trainings(**kw)]
    assert names(rating=5) == ['A']
    assert names(rating=3) == ['B']
    assert names(rating=database.RATING_UNRATED) == ['C']
    assert names(rating=database.RATING_ALL) == ['A', 'B', 'C']


def test_list_trainings_sorting(db):
    a = add_plan(db, 'Bravo', 500)
    b = add_plan(db, 'Alpha', 3000)
    c = add_plan(db, 'Charlie', 1500)
    db.set_rating(a, 2)
    db.set_rating(c, 5)
    names = lambda sort: [t['name'] for t in db.list_trainings(sort=sort)]
    assert names('Name') == ['Alpha', 'Bravo', 'Charlie']
    assert names('Date') == ['Charlie', 'Alpha', 'Bravo']
    assert names('Distance') == ['Alpha', 'Charlie', 'Bravo']
    assert names('Rating')[:2] == ['Charlie', 'Bravo']
    assert names('not a sort') == names('Name')                  # whitelist falls back, no injection


def test_rating_validation_and_clearing(db):
    tid = add_plan(db)
    for bad in (0, 6, -1):
        with pytest.raises(ValueError):
            db.set_rating(tid, bad)
    db.set_rating(tid, 4)
    assert db.get_training_details(tid)['rating'] == 4
    db.set_rating(tid, None)
    assert db.get_training_details(tid)['rating'] is None


def test_toggle_favorite_and_usage_count(db):
    tid = add_plan(db)
    assert db.get_training_details(tid)['favorite'] is False
    db.toggle_favorite(tid)
    assert db.get_training_details(tid)['favorite'] is True
    db.toggle_favorite(tid)
    assert db.get_training_details(tid)['favorite'] is False
    db.mark_training_used(tid)
    db.mark_training_used(tid)
    assert db.get_training_details(tid)['usage_count'] == 2


def test_comments_newest_first_and_blank_ignored(db):
    tid = add_plan(db)
    db.add_comment(tid, 'first')
    db.add_comment(tid, '   ')
    db.add_comment(tid, 'second')
    comments = [c for c, _ in db.get_training_details(tid)['comments']]
    assert comments == ['second', 'first']


# ---------------------------------------------------------------- templates and settings

def test_template_flag_filter_and_toggle(db):
    plain = add_plan(db, 'Plain')
    tpl = add_plan(db, 'Tpl', is_template=True)
    assert db.get_training_details(tpl)['is_template'] is True
    assert [t['name'] for t in db.list_trainings(templates=True)] == ['Tpl']
    assert [t['name'] for t in db.list_trainings(templates=False)] == ['Plain']
    assert len(db.list_trainings()) == 2
    assert {t['name']: t['is_template'] for t in db.list_trainings()} == {'Plain': False, 'Tpl': True}
    db.set_template(plain, True)
    db.set_template(tpl, False)
    assert [t['name'] for t in db.list_trainings(templates=True)] == ['Plain']


def test_old_database_without_is_template_column_is_migrated(tmp_path):
    path = tmp_path / 'old.db'
    conn = sqlite3.connect(path)
    conn.executescript('''
        CREATE TABLE saved_trainings (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT,
            created_at TIMESTAMP, last_modified TIMESTAMP, total_distance INTEGER, training_data TEXT NOT NULL,
            favorite BOOLEAN DEFAULT 0, rating INTEGER, usage_count INTEGER DEFAULT 0, category_id INTEGER);
        INSERT INTO saved_trainings (name, total_distance, training_data) VALUES ('Existing', 500, '[]');
    ''')
    conn.close()
    db = Database(path)
    (plan,) = db.list_trainings(templates=False)               # NULL/0 counts as a plain plan
    assert plan['name'] == 'Existing' and plan['is_template'] is False
    assert db.list_trainings(templates=True) == []


def test_starter_templates_added_once_with_correct_totals(db):
    added = db.add_starter_templates()
    assert added == len(database.STARTER_TEMPLATES) > 0
    assert db.add_starter_templates() == 0                      # idempotent
    templates = db.list_trainings(templates=True)
    assert len(templates) == added
    for t in templates:
        name, sections = db.get_training(t['id'])
        assert t['total_distance'] == sum(s['total'] for s in sections) > 0
        assert all(ex['amount'] and ex['distance'] for s in sections for ex in s['exercises'])


def test_starter_template_does_not_clash_with_same_named_plain_plan(db):
    add_plan(db, 'Starter - Endurance')                          # a plain plan with the same name
    assert db.add_starter_templates() == len(database.STARTER_TEMPLATES)


def test_settings_roundtrip_default_and_overwrite(db):
    assert db.get_setting('coach') == ''
    assert db.get_setting('coach', 'nobody') == 'nobody'
    db.set_setting('coach', 'Robert')
    db.set_setting('coach', 'Robert J')
    assert db.get_setting('coach') == 'Robert J'
