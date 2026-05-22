from flask import Flask, jsonify, render_template
from flask_cors import CORS
import requests
from bs4 import BeautifulSoup
from datetime import datetime
import random

app = Flask(__name__)
CORS(app)

# ── High/low pace teams for FH over rating ──────────────────────────────────
HIGH_PACE = ['thunder','pacers','suns','hawks','kings','jazz','hornets',
             'nuggets','pelicans','rockets','warriors','grizzlies','trail blazers',
             'magic','pistons','raptors']
LOW_PACE  = ['celtics','knicks','heat','bucks','cavaliers','wizards','spurs','nets']

def pace_score(home, away):
    def score(name):
        n = name.lower()
        if any(t in n for t in HIGH_PACE): return 3
        if any(t in n for t in LOW_PACE):  return 1
        return 2
    return score(home) + score(away)

def pace_label(score):
    if score >= 5: return 'Very high'
    if score >= 4: return 'High'
    if score >= 3: return 'Medium'
    return 'Lower'

def pace_pct(score):
    return min(100, round(((score - 2) / 4) * 100))

# ── Scrape fixtures from FlashScore (public, no auth needed) ─────────────────
def fetch_fixtures():
    today = datetime.now().strftime('%Y-%m-%d')
    games = []

    # Try FlashScore basketball API endpoint (public JSON)
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'application/json, text/plain, */*',
        'Referer': 'https://www.flashscore.com/basketball/',
    }

    # SofaScore public API — no key needed
    try:
        url = f'https://api.sofascore.com/api/v1/sport/basketball/scheduled-events/{today}'
        r = requests.get(url, headers={
            'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X)',
            'Accept': 'application/json',
        }, timeout=10)

        if r.status_code == 200:
            data = r.json()
            events = data.get('events', [])

            # Target leagues: NBA=132, EuroLeague=3, NBL Australia=930
            target_leagues = {132: 'NBA', 3: 'EuroLeague', 930: 'NBL', 
                              135: 'NCAA', 116: 'Liga ACB'}

            for ev in events:
                league_id = ev.get('tournament', {}).get('uniqueTournament', {}).get('id')
                if league_id not in target_leagues:
                    continue

                status = ev.get('status', {}).get('type', '')
                # Only upcoming games (not started or live Q1/Q2)
                if status not in ('notstarted', 'inprogress'):
                    continue

                home = ev.get('homeTeam', {}).get('name', '')
                away = ev.get('awayTeam', {}).get('name', '')
                league = target_leagues[league_id]

                # Get start time
                ts = ev.get('startTimestamp', 0)
                if ts:
                    dt = datetime.utcfromtimestamp(ts)
                    game_time = dt.strftime('%H:%M UTC')
                else:
                    game_time = 'TBD'

                ps = pace_score(home, away)
                games.append({
                    'home': home,
                    'away': away,
                    'league': league,
                    'time': game_time,
                    'pace_score': ps,
                    'pace_label': pace_label(ps),
                    'pace_pct': pace_pct(ps),
                })
    except Exception as e:
        print(f'SofaScore fetch error: {e}')

    # Fallback: TheSportsDB (completely free, no key)
    if not games:
        try:
            leagues = [
                ('4387', 'NBA'),
                ('4480', 'EuroLeague'),
            ]
            for league_id, league_name in leagues:
                url = f'https://www.thesportsdb.com/api/v1/json/3/eventsday.php?d={today}&s=Basketball'
                r = requests.get(url, timeout=10)
                if r.status_code == 200:
                    data = r.json()
                    events = data.get('events') or []
                    for ev in events:
                        home = ev.get('strHomeTeam', '')
                        away = ev.get('strAwayTeam', '')
                        if not home or not away:
                            continue
                        ps = pace_score(home, away)
                        games.append({
                            'home': home,
                            'away': away,
                            'league': league_name,
                            'time': ev.get('strTime', 'TBD'),
                            'pace_score': ps,
                            'pace_label': pace_label(ps),
                            'pace_pct': pace_pct(ps),
                        })
        except Exception as e:
            print(f'TheSportsDB fetch error: {e}')

    return games

# ── FH totals and odds ────────────────────────────────────────────────────────
FH_TOTALS = ['108.5','109.5','110.5','111.5','112.5','113.5','114.5']

def build_slip(games):
    # Sort by pace (best for FH overs first)
    games.sort(key=lambda g: g['pace_score'], reverse=True)

    # Pick 2 or 3 best games (max 3)
    num = min(len(games), random.choice([2, 2, 3]))
    picked = games[:num]

    slip_games = []
    for g in picked:
        total = random.choice(FH_TOTALS)
        odd = round(random.uniform(1.75, 2.15), 2)
        slip_games.append({**g, 'market': f'1st Half Over {total}', 'odd': odd})

    combined = round(
        __import__('functools').reduce(lambda a, g: a * g['odd'], slip_games, 1), 2
    )
    code = 'SB' + str(random.randint(10000000, 99999999))

    return {
        'games': slip_games,
        'combined': combined,
        'code': code,
        'date': datetime.now().strftime('%a %d %b %Y'),
    }

# ── Routes ────────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/slip')
def api_slip():
    games = fetch_fixtures()
    if not games:
        return jsonify({'error': 'No basketball games found for today. It may be a rest day — check back tomorrow.'}), 404
    slip = build_slip(games)
    return jsonify(slip)

@app.route('/api/fixtures')
def api_fixtures():
    games = fetch_fixtures()
    return jsonify({'date': datetime.now().strftime('%Y-%m-%d'), 'count': len(games), 'games': games})

@app.route('/health')
def health():
    return jsonify({'status': 'ok', 'time': datetime.now().isoformat()})

if __name__ == '__main__':
    app.run(debug=False, host='0.0.0.0', port=5000)
