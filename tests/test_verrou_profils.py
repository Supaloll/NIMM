# -*- coding: utf-8 -*-
"""Verrou des profils à PIN et droits du propriétaire. Travaille sur une copie
temporaire de NIMM : les données de l'installation ne sont pas touchées."""
import os
import shutil
import sys
import tempfile

_source = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
d = os.path.join(tempfile.mkdtemp(), 'nimm')
shutil.copytree(_source, d, ignore=shutil.ignore_patterns('data', '.git', '.env'))
os.makedirs(os.path.join(d, 'data'))
os.chdir(d)
sys.path.insert(0, d)

from fastapi.testclient import TestClient
import core.database as db
import main

db._user_ctx.set('')
c = TestClient(main.app, base_url='http://localhost')


def t(label, r, want):
    assert r.status_code == want, (label, r.status_code, r.text[:200])
    print('OK ', label)
db._user_ctx.set('')
for i,a in (('boss',True),('ami',False),('libre',False)): db.create_user(i,i,admin=a)
db._user_ctx.set(''); db.set_user_pin('boss','1111'); db.set_user_pin('ami','2222')
H=lambda u,**k: {'X-User-ID':u,**k}
tok=c.post('/api/users/boss/unlock',json={'pin':'1111'},headers=H('boss')).json()['token']
B=H('boss',**{'X-Unlock-Token':tok})
ta=c.post('/api/users/ami/unlock',json={'pin':'2222'}).json()['token']; A=H('ami',**{'X-Unlock-Token':ta})
t('lecture sans PIN refusée', c.get('/api/threads',headers=H('boss')),403)
t('lecture avec PIN', c.get('/api/threads',headers=B),200)
t('profil libre', c.get('/api/threads',headers=H('libre')),200)
t('jeton d\'un autre', c.get('/api/threads',headers=H('boss',**{'X-Unlock-Token':ta})),403)
t('liste profils verrouillé', c.get('/api/users',headers=H('boss')),200)
t('repli anonyme', c.get('/api/voice/profiles'),403)
t('user_id dans le corps', c.post('/api/chat',json={'user_id':'boss','message':'x','thread_id':'t'},headers=H('libre')),403)
t('ami crée', c.post('/api/users',json={'id':'z','name':'z','admin':True},headers=A),403)
t('anonyme crée', c.post('/api/users',json={'id':'z','name':'z','admin':True}),403)
t('onboarding pirate', c.post('/api/onboarding',json={'name':'Intrus'},headers=A),403)
t('ami supprime', c.delete('/api/users/libre',headers=A),403)
t('ami se fait admin', c.patch('/api/users/ami',json={'admin':True},headers=A),403)
t('ami renomme un autre', c.patch('/api/users/libre',json={'name':'q'},headers=A),403)
t('ami se renomme', c.patch('/api/users/ami',json={'name':'Ami'},headers=A),200)
t('ami pose PIN sur libre', c.post('/api/users/libre/set-pin',json={'pin':'9'},headers=A),403)
t('ami lie tailscale', c.post('/api/users/boss/ts-login',json={'ts_login':'a@b'},headers=A),403)
t('ami met à jour', c.post('/api/update',headers=A),403)
t('boss usurpé met à jour', c.post('/api/update',headers=H('boss')),403)
t('ami règle code', c.post('/api/settings/code-reserve',json={'reserve':False},headers=A),403)
code={'code':'print(40+2)','thread_id':'t','confirm_scope':'once'}
r=c.post('/api/coanimm/run_code_direct',json=code,headers=A)
assert 'réservée' in r.text, ('ami code:', r.text[:200])
print('OK  ami code:')
r=c.post('/api/coanimm/run_code_stream',json=code,headers=A)
assert 'réservée' in r.text, ('ami stream:', r.text[:200])
print('OK  ami stream:')
r=c.post('/api/coanimm/run_code_direct',json=code,headers=B)
assert '42' in r.text, ('boss code:', r.text[:200])
print('OK  boss code:')
r=c.post('/api/coanimm/run_code_stream',json=code,headers=B)
assert '42' in r.text, ('boss stream:', r.text[:200])
print('OK  boss stream:')
t('boss ouvre', c.post('/api/settings/code-reserve',json={'reserve':False},headers=B),200)
r=c.post('/api/coanimm/run_code_direct',json=code,headers=A)
assert '42' in r.text, ('ami code ouvert:', r.text[:200])
print('OK  ami code ouvert:')
t('boss crée', c.post('/api/users',json={'id':'n','name':'n'},headers=B),200)
t('boss réinitialise ami', c.post('/api/users/ami/set-pin',json={'pin':'3333'},headers=B),200)
t('ancien jeton ami mort', c.get('/api/threads',headers=A),403)
s=db.jeton_script('boss'); t('jeton de script', c.get('/api/threads',headers=H('boss',**{'X-Script-Token':s})),200)
db.set_user_ts_login('boss','f@x'); t('tailscale lié', c.get('/api/threads',headers=H('boss',**{'Tailscale-User-Login':'f@x'})),200)
r=c.post('/api/users/boss/set-pin',json={'pin':'4444','current_pin':'1111'},headers=B); t('boss change', r,200)
t('nouveau jeton', c.get('/api/threads',headers=H('boss',**{'X-Unlock-Token':r.json()['token']})),200)
for i in range(5): c.post('/api/users/ami/unlock',json={'pin':'0'})
t('blocage après 5', c.post('/api/users/ami/unlock',json={'pin':'3333'}),429)
print('TOUS LES TESTS PASSENT')
