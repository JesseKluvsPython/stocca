"""The 60 real players Stocca lists at launch, plus opponent pools for simulated fixtures.

Squads reflect the 2025-26 season. Transfers happen: edit this list (or run
the API sync, which matches players by name and team) to keep it current.
`base` is the player's starting valuation in virtual dollars, roughly tracking
how highly the market rates them; `float` is the number of virtual shares in
circulation (market depth). Bigger stars get deeper markets, so one order moves
their price less.
"""

from typing import TypedDict


class PlayerSeed(TypedDict):
    name: str
    team: str
    league: str
    position: str
    nationality: str
    base: float


PLAYERS: list[PlayerSeed] = [
    # ---- Premier League ----
    {"name": "Erling Haaland", "team": "Manchester City", "league": "Premier League", "position": "FWD", "nationality": "Norway", "base": 188},
    {"name": "Phil Foden", "team": "Manchester City", "league": "Premier League", "position": "MID", "nationality": "England", "base": 118},
    {"name": "Rodri", "team": "Manchester City", "league": "Premier League", "position": "MID", "nationality": "Spain", "base": 122},
    {"name": "Rúben Dias", "team": "Manchester City", "league": "Premier League", "position": "DEF", "nationality": "Portugal", "base": 84},
    {"name": "Mohamed Salah", "team": "Liverpool", "league": "Premier League", "position": "FWD", "nationality": "Egypt", "base": 142},
    {"name": "Florian Wirtz", "team": "Liverpool", "league": "Premier League", "position": "MID", "nationality": "Germany", "base": 151},
    {"name": "Alexander Isak", "team": "Liverpool", "league": "Premier League", "position": "FWD", "nationality": "Sweden", "base": 139},
    {"name": "Virgil van Dijk", "team": "Liverpool", "league": "Premier League", "position": "DEF", "nationality": "Netherlands", "base": 78},
    {"name": "Alisson Becker", "team": "Liverpool", "league": "Premier League", "position": "GK", "nationality": "Brazil", "base": 61},
    {"name": "Bukayo Saka", "team": "Arsenal", "league": "Premier League", "position": "FWD", "nationality": "England", "base": 156},
    {"name": "Martin Ødegaard", "team": "Arsenal", "league": "Premier League", "position": "MID", "nationality": "Norway", "base": 112},
    {"name": "Declan Rice", "team": "Arsenal", "league": "Premier League", "position": "MID", "nationality": "England", "base": 124},
    {"name": "William Saliba", "team": "Arsenal", "league": "Premier League", "position": "DEF", "nationality": "France", "base": 97},
    {"name": "Viktor Gyökeres", "team": "Arsenal", "league": "Premier League", "position": "FWD", "nationality": "Sweden", "base": 117},
    {"name": "David Raya", "team": "Arsenal", "league": "Premier League", "position": "GK", "nationality": "Spain", "base": 52},
    {"name": "Cole Palmer", "team": "Chelsea", "league": "Premier League", "position": "MID", "nationality": "England", "base": 149},
    {"name": "Moisés Caicedo", "team": "Chelsea", "league": "Premier League", "position": "MID", "nationality": "Ecuador", "base": 104},
    {"name": "Enzo Fernández", "team": "Chelsea", "league": "Premier League", "position": "MID", "nationality": "Argentina", "base": 88},
    {"name": "Bruno Fernandes", "team": "Manchester United", "league": "Premier League", "position": "MID", "nationality": "Portugal", "base": 79},
    {"name": "Bryan Mbeumo", "team": "Manchester United", "league": "Premier League", "position": "FWD", "nationality": "Cameroon", "base": 76},
    {"name": "Ollie Watkins", "team": "Aston Villa", "league": "Premier League", "position": "FWD", "nationality": "England", "base": 66},
    {"name": "Emiliano Martínez", "team": "Aston Villa", "league": "Premier League", "position": "GK", "nationality": "Argentina", "base": 38},
    {"name": "Bruno Guimarães", "team": "Newcastle United", "league": "Premier League", "position": "MID", "nationality": "Brazil", "base": 82},
    {"name": "Jarrod Bowen", "team": "West Ham United", "league": "Premier League", "position": "FWD", "nationality": "England", "base": 54},
    # ---- La Liga ----
    {"name": "Kylian Mbappé", "team": "Real Madrid", "league": "La Liga", "position": "FWD", "nationality": "France", "base": 192},
    {"name": "Vinícius Júnior", "team": "Real Madrid", "league": "La Liga", "position": "FWD", "nationality": "Brazil", "base": 171},
    {"name": "Jude Bellingham", "team": "Real Madrid", "league": "La Liga", "position": "MID", "nationality": "England", "base": 176},
    {"name": "Federico Valverde", "team": "Real Madrid", "league": "La Liga", "position": "MID", "nationality": "Uruguay", "base": 121},
    {"name": "Trent Alexander-Arnold", "team": "Real Madrid", "league": "La Liga", "position": "DEF", "nationality": "England", "base": 86},
    {"name": "Thibaut Courtois", "team": "Real Madrid", "league": "La Liga", "position": "GK", "nationality": "Belgium", "base": 48},
    {"name": "Lamine Yamal", "team": "FC Barcelona", "league": "La Liga", "position": "FWD", "nationality": "Spain", "base": 198},
    {"name": "Pedri", "team": "FC Barcelona", "league": "La Liga", "position": "MID", "nationality": "Spain", "base": 141},
    {"name": "Raphinha", "team": "FC Barcelona", "league": "La Liga", "position": "FWD", "nationality": "Brazil", "base": 109},
    {"name": "Robert Lewandowski", "team": "FC Barcelona", "league": "La Liga", "position": "FWD", "nationality": "Poland", "base": 58},
    {"name": "Jules Koundé", "team": "FC Barcelona", "league": "La Liga", "position": "DEF", "nationality": "France", "base": 71},
    {"name": "Julián Álvarez", "team": "Atlético Madrid", "league": "La Liga", "position": "FWD", "nationality": "Argentina", "base": 128},
    {"name": "Antoine Griezmann", "team": "Atlético Madrid", "league": "La Liga", "position": "FWD", "nationality": "France", "base": 46},
    {"name": "Jan Oblak", "team": "Atlético Madrid", "league": "La Liga", "position": "GK", "nationality": "Slovenia", "base": 36},
    # ---- Bundesliga ----
    {"name": "Harry Kane", "team": "Bayern Munich", "league": "Bundesliga", "position": "FWD", "nationality": "England", "base": 136},
    {"name": "Jamal Musiala", "team": "Bayern Munich", "league": "Bundesliga", "position": "MID", "nationality": "Germany", "base": 158},
    {"name": "Michael Olise", "team": "Bayern Munich", "league": "Bundesliga", "position": "FWD", "nationality": "France", "base": 131},
    {"name": "Joshua Kimmich", "team": "Bayern Munich", "league": "Bundesliga", "position": "MID", "nationality": "Germany", "base": 74},
    {"name": "Manuel Neuer", "team": "Bayern Munich", "league": "Bundesliga", "position": "GK", "nationality": "Germany", "base": 24},
    {"name": "Serhou Guirassy", "team": "Borussia Dortmund", "league": "Bundesliga", "position": "FWD", "nationality": "Guinea", "base": 63},
    # ---- Serie A ----
    {"name": "Lautaro Martínez", "team": "Inter", "league": "Serie A", "position": "FWD", "nationality": "Argentina", "base": 112},
    {"name": "Nicolò Barella", "team": "Inter", "league": "Serie A", "position": "MID", "nationality": "Italy", "base": 83},
    {"name": "Alessandro Bastoni", "team": "Inter", "league": "Serie A", "position": "DEF", "nationality": "Italy", "base": 77},
    {"name": "Rafael Leão", "team": "AC Milan", "league": "Serie A", "position": "FWD", "nationality": "Portugal", "base": 92},
    {"name": "Luka Modrić", "team": "AC Milan", "league": "Serie A", "position": "MID", "nationality": "Croatia", "base": 31},
    {"name": "Mike Maignan", "team": "AC Milan", "league": "Serie A", "position": "GK", "nationality": "France", "base": 44},
    {"name": "Kenan Yıldız", "team": "Juventus", "league": "Serie A", "position": "FWD", "nationality": "Türkiye", "base": 89},
    {"name": "Scott McTominay", "team": "Napoli", "league": "Serie A", "position": "MID", "nationality": "Scotland", "base": 68},
    # ---- Ligue 1 ----
    {"name": "Ousmane Dembélé", "team": "Paris Saint-Germain", "league": "Ligue 1", "position": "FWD", "nationality": "France", "base": 133},
    {"name": "Khvicha Kvaratskhelia", "team": "Paris Saint-Germain", "league": "Ligue 1", "position": "FWD", "nationality": "Georgia", "base": 127},
    {"name": "Vitinha", "team": "Paris Saint-Germain", "league": "Ligue 1", "position": "MID", "nationality": "Portugal", "base": 114},
    {"name": "Achraf Hakimi", "team": "Paris Saint-Germain", "league": "Ligue 1", "position": "DEF", "nationality": "Morocco", "base": 96},
    {"name": "Marquinhos", "team": "Paris Saint-Germain", "league": "Ligue 1", "position": "DEF", "nationality": "Brazil", "base": 49},
    # ---- Rest of the world ----
    {"name": "Lionel Messi", "team": "Inter Miami", "league": "MLS", "position": "FWD", "nationality": "Argentina", "base": 72},
    {"name": "Cristiano Ronaldo", "team": "Al Nassr", "league": "Saudi Pro League", "position": "FWD", "nationality": "Portugal", "base": 41},
    {"name": "Harvey Elliott", "team": "Aston Villa", "league": "Premier League", "position": "MID", "nationality": "England", "base": 43},
]

# Real clubs used as opponents when a tracked team needs someone to play.
OPPONENTS: dict[str, list[str]] = {
    "Premier League": ["Tottenham Hotspur", "Brighton", "Brentford", "Crystal Palace", "Fulham", "Everton", "Bournemouth",
                       "Nottingham Forest", "Wolves", "Leeds United", "Burnley", "Sunderland"],
    "La Liga": ["Sevilla", "Real Sociedad", "Villarreal", "Real Betis", "Athletic Club", "Valencia", "Girona", "Celta Vigo", "Osasuna"],
    "Bundesliga": ["Bayer Leverkusen", "RB Leipzig", "Eintracht Frankfurt", "VfB Stuttgart", "SC Freiburg", "Wolfsburg", "Union Berlin"],
    "Serie A": ["Atalanta", "AS Roma", "Lazio", "Fiorentina", "Bologna", "Torino", "Como"],
    "Ligue 1": ["Olympique de Marseille", "AS Monaco", "LOSC Lille", "OGC Nice", "Olympique Lyonnais", "RC Lens", "Stade Rennais"],
    "MLS": ["LA Galaxy", "LAFC", "Columbus Crew", "FC Cincinnati", "Orlando City", "Seattle Sounders"],
    "Saudi Pro League": ["Al Hilal", "Al Ittihad", "Al Ahli", "Al Qadsiah", "Al Shabab", "Al Ettifaq"],
}
