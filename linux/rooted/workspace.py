"""Small, additive preference store for the single local learner."""
from contextlib import closing

DEFAULTS = {'theme':'dark','text_size':16}


def _ensure(db):
    db.execute('CREATE TABLE IF NOT EXISTS workspace_preferences (id INTEGER PRIMARY KEY CHECK(id=1), theme TEXT NOT NULL, text_size INTEGER NOT NULL)')
    db.execute('INSERT OR IGNORE INTO workspace_preferences VALUES (1,?,?)',(DEFAULTS['theme'],DEFAULTS['text_size']))


def preferences(store):
    with closing(store.connect()) as db:
        with db:
            _ensure(db)
        theme,size=db.execute('SELECT theme,text_size FROM workspace_preferences WHERE id=1').fetchone()
    return {'theme':theme,'text_size':size}


def set_preferences(store,body):
    if not isinstance(body,dict):raise ValueError('Expected appearance settings')
    with closing(store.connect()) as db:
        with db:
            _ensure(db)
        db.execute('BEGIN IMMEDIATE')
        try:
            theme,size=db.execute('SELECT theme,text_size FROM workspace_preferences WHERE id=1').fetchone()
            theme=body.get('theme',theme);size=body.get('text_size',size)
            if not isinstance(theme,str) or theme not in ('dark','light'):raise ValueError('Choose dark or light appearance')
            if type(size) is not int or size not in (16,18,20):raise ValueError('Choose a text size of 16, 18 or 20')
            db.execute('UPDATE workspace_preferences SET theme=?,text_size=? WHERE id=1',(theme,size))
            db.commit()
        except Exception:
            db.rollback();raise
    return {'theme':theme,'text_size':size}
