"""Starter workout templates offered through Templates > Add starter templates.

Each template is (name, training category, sections); a section is a list of
(amount, distance, description, rest_time) tuples. They are only added on request.
"""

STARTER_TEMPLATES = [
    ('Starter - Endurance', 'Endurance', [
        [('1', '400m', 'Freestyle easy', '30s'), ('4', '50m', 'Drill', '15s')],
        [('6', '200m', 'Freestyle steady', '20s')],
        [('1', '200m', 'Choice easy', '0s')],
    ]),
    ('Starter - Sprint', 'Speed', [
        [('1', '300m', 'Freestyle easy', '30s'), ('4', '50m', 'Kick', '15s')],
        [('10', '50m', 'Sprint', '40s'), ('4', '100m', 'Freestyle fast', '30s')],
        [('1', '200m', 'Choice easy', '0s')],
    ]),
    ('Starter - Technique', 'Technique', [
        [('1', '400m', 'Freestyle easy', '30s')],
        [('4', '50m', 'Catch-up drill', '20s'), ('4', '50m', 'Fingertip drag drill', '20s'),
         ('4', '50m', 'Single arm drill', '20s'), ('6', '100m', 'Freestyle focus on form', '20s')],
        [('1', '200m', 'Choice easy', '0s')],
    ]),
    ('Starter - Recovery', 'Recovery', [
        [('1', '400m', 'Choice easy', '0s')],
        [('4', '100m', 'Backstroke easy', '20s'), ('4', '100m', 'Breaststroke easy', '20s')],
    ]),
]


def as_exercises(section):
    """[(amount, distance, description, rest)] -> [{'amount':..., ...}]"""
    return [{'amount': a, 'distance': d, 'description': desc, 'rest_time': r}
            for a, d, desc, r in section]
