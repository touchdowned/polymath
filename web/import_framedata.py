"""Import Street Fighter III: 3rd Strike frame data into fighter.js.

Source: the open-source Frame Assistant Tool (https://github.com/D4RKONION/FAT), file
src/js/constants/framedata/3SFrameData.json. Only the numbers are used (startup, active, recovery, advantage, damage, stun,
cancel flags, health, stun gauge, Super meter sizes).  Usage:  python3 import_framedata.py /path/to/3SFrameData.json
Rewrites the block between FD3S-BEGIN and FD3S-END in app/fighter.js.
"""
import json, os, re, sys
src = json.load(open(sys.argv[1])); HERE = os.path.dirname(os.path.abspath(__file__)); JS = os.path.join(HERE, '..', 'app', 'fighter.js')
WHO = {'ace': 'Ryu', 'jab': 'Ken', 'coach': 'Urien', 'tank': 'Hugo'}
num = lambda v: (int(re.match(r'-?\d+', str(v)).group()) if v is not None and re.match(r'-?\d+', str(v)) else None)
def row(m):          # [startup, active, recovery, onHit, onBlock, damage, stun, special-cancel, self-chain, knocks down, kara range]
    xx = m.get('xx') or []
    return [num(m.get('startup')), num(m.get('active')), num(m.get('recovery')), num(m.get('onHit')), num(m.get('onBlock')), num(m.get('dmg')), num(m.get('stun')),
            1 if ('sp' in xx or 'su' in xx) else 0, 1 if 'self' in xx else 0, 1 if str(m.get('onHit')) == 'D' else 0, num(m.get('karaRange')) or 0]
CMD = {'ace': ['Sakotsu Wari', 'Kyuubi Kudaki'], 'jab': ['Fumikomi Maegeri', 'Inazuma Kakato Wari (Short)', 'Shiden Kakato Otoshi'], 'coach': ['Quarrel Upper', 'Quarrel Kick', 'Terrible Smash'], 'tank': ['Hammer Hook', 'Body Press']}
UOH = {'ace': 'Straight Hit', 'jab': 'Straight Hit', 'coach': 'Elbow Strike', 'tank': 'Knee Attack'}
THR = {'ace': 'Seoi Nage', 'jab': 'Seoi Nage', 'coach': 'Spartan Bomb', 'tank': 'Body Slam'}
SPEC = {   # motion slot -> [light, medium, heavy, EX]
  'ace': {'qcfP': ['LP Hadouken', 'MP Hadouken', 'HP Hadouken', 'EX Hadouken'], 'dpP': ['LP Shoryuken', 'MP Shoryuken', 'HP Shoryuken', 'EX Shoryuken'],
          'qcbK': ['LK Tatsumaki Senpukyaku', 'MK Tatsumaki Senpukyaku', 'HK Tatsumaki Senpukyaku', 'EX Tatsumaki Senpukyaku'], 'qcfK': ['LK Joudan Sokutou Geri', 'MK Joudan Sokutou Geri', 'HK Joudan Sokutou Geri', 'EX Joudan Sokutou Geri']},
  'jab': {'qcfP': ['LP Hadouken', 'MP Hadouken', 'HP Hadouken', 'EX Hadouken'], 'dpP': ['LP Shoryuken', 'MP Shoryuken', 'HP Shoryuken', 'EX Shoryuken'],
          'qcbK': ['LK Tatsumaki Senpukyaku', 'MK Tatsumaki Senpukyaku', 'HK Tatsumaki Senpukyaku', 'EX Tatsumaki Senpukyaku']},
  'coach': {'qcfP': ['LP Metallic Sphere', 'MP Metallic Sphere', 'HP Metallic Sphere', 'EX Metallic Sphere'], 'dpP': ['LP Dangerous Headbutt', 'MP Headbutt', 'HP Headbutt', 'EX Headbutt'],
            'qcfK': ['LK Chariot Tackle', 'MK Chariot Tackle', 'HK Chariot Tackle', 'EX Chariot Tackle'], 'qcbK': ['Violence Knee Drop', 'Violence Knee Drop', 'Violence Knee Drop', 'EX Violence Knee Drop']},
  'tank': {'qcfP': ['LK Monster Lariat', 'MK Monster Lariat', 'HK Monster Lariat', 'EX Monster Lariat'], 'qcbP': ['LP Giant Palm Bomber', 'MP Giant Palm Bomber', 'HP Giant Palm Bomber', 'EX Giant Palm Bomber'],
           'dpP': ['LK Shootdown Backbreaker', 'MK Shootdown Backbreaker', 'HK Shootdown Backbreaker', 'HK Shootdown Backbreaker'],
           'qcbK': ['LP Moonsault Press', 'MP Moonsault Press', 'HP Moonsault Press', 'HP Moonsault Press'], 'qcfK': ['LK Meat Squasher', 'MK Meat Squasher', 'HK Meat Squasher', 'HK Meat Squasher']}}
SUPER = {'ace': ['Shinkuu Hadouken', 'Shin Shoryuken', 'Denjin Hadouken (Lv 1)'], 'jab': ['Shoryureppa', 'Shinryuken', 'Shipuujinrai Kyaku'],
         'coach': ['Tyrant Punish', 'Temporal Thunder', 'Aegis Reflector'], 'tank': ['Gigas Breaker', 'MK Megaton Press', 'Hammer Frenzy']}
out = {}
for ch, name in WHO.items():
    M = src[name]['moves']['normal']; st = src[name]['stats']; o = {'from': name, 'n': {}, 'cmd': [], 'spec': {}, 'sa': []}
    for pre, lab in (('s', ''), ('c', 'Crouch '), ('j', 'Jump ')):
        for b in ('LP', 'MP', 'HP', 'LK', 'MK', 'HK'):
            if pre == 's':
                far = M.get('Far ' + b) or M.get('Stand ' + b); close = M.get('Close ' + b)
                if far: o['n']['s' + b] = row(far)
                if close: o['n']['cl' + b] = row(close)
                if not far and close: o['n']['s' + b] = row(close)
            elif M.get(lab + b): o['n'][pre + b] = row(M[lab + b])
            if pre == 'j' and M.get('Jump %s (Neutral)' % b): o['n']['nj' + b] = row(M['Jump %s (Neutral)' % b])
    o['n']['uoh'] = row(M[UOH[ch]]); o['n']['thr'] = row(M[THR[ch]])
    o['cmd'] = [row(M[k]) for k in CMD[ch]]
    o['spec'] = {slot: [row(M[k]) for k in names] for slot, names in SPEC[ch].items()}
    o['sa'] = [row(M[k]) for k in SUPER[ch]]
    bars = [st.get('SA%d (stock/size)' % i) for i in (1, 2, 3)]
    ms = st if st.get('nJump') else src['Ken']['stats']          # Ryu and Urien have no movement stats in the source: Ken's are used (Ryu's are the same in the game)
    tri = lambda v: [int(x) for x in re.findall(r'\d+', str(v))[1:4]]
    o['stats'] = {'health': st.get('health'), 'stun': st.get('stun'), 'bars': [[int(x) for x in b.split('/')] if b else None for b in bars],
                  'move': {'nJ': tri(ms['nJump']), 'sJ': tri(ms['nSuperJump']), 'fDash': ms['fDash'], 'bDash': ms['bDash'], 'wake': [ms['wakeupNormal'], ms['wakeupQuick']]}}
    out[ch] = o
    print(ch, name, len(o['n']), 'normals,', sum(k.startswith('cl') for k in o['n']), 'close versions; health', st.get('health'), 'stun', st.get('stun'), bars)
js = open(JS).read(); a, b = js.index('/*FD3S-BEGIN*/'), js.index('/*FD3S-END*/')
open(JS, 'w').write(js[:a] + '/*FD3S-BEGIN*/\nconst FD3S=' + json.dumps(out, separators=(',', ':')) + ';\n' + js[b:])
