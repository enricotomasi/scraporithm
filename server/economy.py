"""Free, non-transferable, game-only virtual Tokens. No real-money interface."""
import time
from datetime import datetime, UTC

from server.storage import database

START_TOKENS = 100
MIN_BALANCE = 1
MAX_STAKE = 25
MAX_BALANCE = 1_000_000
MIN_CLOCK = 10
WEAPON_PRICES = {"rapida": 20, "pesante": 35}
COSMETIC_PRICES = {"strisce": 10, "cornice": 15}
DAILY_REWARD_LIMIT = 10


def migrate(db):
    # Keep column additions, the one-time legacy balance credit, and all
    # wallet tables in a single transaction. A power loss cannot leave a
    # migrated column with the legacy credit omitted.
    db.execute("BEGIN IMMEDIATE")
    columns = {row[1] for row in db.execute("PRAGMA table_info(profiles)")}
    if "tokens" not in columns:
        db.execute(f"ALTER TABLE profiles ADD COLUMN tokens INTEGER NOT NULL DEFAULT {START_TOKENS} CHECK(tokens>=0)")
        db.execute("UPDATE profiles SET tokens=MIN(?,tokens+MAX(0,points))", (MAX_BALANCE,))
    if "cosmetics" not in columns:
        db.execute("""ALTER TABLE profiles ADD COLUMN cosmetics TEXT NOT NULL DEFAULT '["standard"]'""")
    schema="""
      CREATE TABLE IF NOT EXISTS session_lineages (
        token TEXT PRIMARY KEY REFERENCES sessions(token) ON DELETE CASCADE, lineage TEXT NOT NULL
      );
      CREATE TABLE IF NOT EXISTS guest_wallets (
        id TEXT PRIMARY KEY, tokens INTEGER NOT NULL DEFAULT 100 CHECK(tokens>=0),
        unlocked TEXT NOT NULL DEFAULT '["standard"]', cosmetics TEXT NOT NULL DEFAULT '["standard"]'
      );
      CREATE TABLE IF NOT EXISTS predictions (
        owner TEXT NOT NULL, match TEXT NOT NULL,
        pick TEXT NOT NULL CHECK(pick IN ('A','B')), stake INTEGER NOT NULL CHECK(stake BETWEEN 1 AND 25),
        odds INTEGER NOT NULL CHECK(odds BETWEEN 100 AND 400), tick INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','won','lost','refunded')),
        payout INTEGER NOT NULL DEFAULT 0 CHECK(payout>=0), created INTEGER NOT NULL,
        paid INTEGER CHECK(paid IS NULL OR (paid>=0 AND paid<=stake)),
        PRIMARY KEY(owner,match)
      );
      CREATE INDEX IF NOT EXISTS predictions_match ON predictions(match,status);
      CREATE INDEX IF NOT EXISTS sessions_guest ON sessions(guest,profile,expires);
      CREATE TABLE IF NOT EXISTS token_rewards (
        owner TEXT NOT NULL, opponent TEXT NOT NULL,
        day TEXT NOT NULL, match TEXT NOT NULL, amount INTEGER NOT NULL,
        PRIMARY KEY(owner,opponent,day)
      );
    """
    for statement in schema.split(";"):
        if statement.strip():db.execute(statement)
    # Nullable for rollback compatibility: the 0.5.0 INSERT omits paid,
    # and every legacy prediction was debited in full.
    prediction_columns={row[1] for row in db.execute("PRAGMA table_info(predictions)")}
    if "paid" not in prediction_columns:
        db.execute("ALTER TABLE predictions ADD COLUMN paid INTEGER CHECK(paid IS NULL OR (paid>=0 AND paid<=stake))")
    db.execute("UPDATE predictions SET paid=stake WHERE paid IS NULL")
    db.execute("INSERT OR IGNORE INTO session_lineages(token,lineage) SELECT token,guest FROM sessions")
    db.execute("""INSERT OR IGNORE INTO guest_wallets(id)
                  SELECT guest FROM sessions WHERE profile IS NULL AND expires>?""",(int(time.time()),))
    # A legacy empty wallet with a pending, fully debited prediction is
    # refunded at startup before applying the minimum, avoiding a double credit.
    for table in ("profiles","guest_wallets"):
        db.execute(f"""UPDATE {table} SET tokens=?
                       WHERE tokens<? AND NOT EXISTS
                       (SELECT 1 FROM predictions WHERE owner={table}.id AND status='pending')""",
                   (MIN_BALANCE,MIN_BALANCE))


def quote(frame):
    """Fixed-point (hundredths) displayed odds from public state only."""
    bots = frame.get("bots", [])
    if len(bots) != 2:
        return None
    strengths = [max(1.0, b["hp"] + .35*b["energy"] + (4 if b["shield"] else 0)) for b in bots]
    # Keep odds between 1.15 and 4.00, round to 0.05 to avoid frantic quote changes.
    shares = [strengths[i] / sum(strengths) for i in range(2)]
    odds = [max(115, min(400, int(round((.95/max(.2375,p))*20))*5)) for p in shares]
    return {"tick": frame["tick"], "odds": dict(zip("AB", odds)),
            "open": 0 < MIN_CLOCK < frame["time"] and min(b["hp"] for b in bots) >= 20}


def wallet(db, owner):
    row=db.execute("SELECT id,tokens,unlocked,cosmetics FROM profiles WHERE id=?",(owner,)).fetchone()
    if row: return "profiles",row
    row=db.execute("SELECT id,tokens,unlocked,cosmetics FROM guest_wallets WHERE id=?",(owner,)).fetchone()
    if row:return "guest_wallets",row
    raise ValueError("Portafoglio non disponibile")


def prune_guests(db):
    db.execute("""DELETE FROM guest_wallets WHERE NOT EXISTS
                  (SELECT 1 FROM sessions WHERE sessions.guest=guest_wallets.id AND sessions.profile IS NULL AND sessions.expires>?)
                  AND NOT EXISTS(SELECT 1 FROM predictions WHERE predictions.owner=guest_wallets.id AND status='pending')""",
               (int(time.time()),))
    db.execute("""DELETE FROM predictions WHERE NOT EXISTS(SELECT 1 FROM profiles WHERE profiles.id=predictions.owner)
                  AND NOT EXISTS(SELECT 1 FROM guest_wallets WHERE guest_wallets.id=predictions.owner)""")
    db.execute("""DELETE FROM token_rewards WHERE NOT EXISTS(SELECT 1 FROM profiles WHERE profiles.id=token_rewards.owner)
                  AND NOT EXISTS(SELECT 1 FROM guest_wallets WHERE guest_wallets.id=token_rewards.owner)""")


def prediction(owner, match):
    with database() as db:
        item = db.execute("SELECT pick,stake,COALESCE(paid,stake) AS paid,odds,tick,status,payout FROM predictions WHERE owner=? AND match=?",
                          (owner, match)).fetchone()
        balance=wallet(db,owner)[1]["tokens"]
        return {"prediction": dict(item) if item else None, "tokens": balance}


def accept(owner, match, pick, stake, odds, tick):
    """Caller validates current live quote while holding the event loop; DB serializes debit."""
    if pick not in ("A","B") or type(stake) is not int or not 1<=stake<=MAX_STAKE:
        raise ValueError("Puntata non valida")
    if type(odds) is not int or not 100<=odds<=400:
        raise ValueError("Quota non valida")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM predictions WHERE owner=? AND match=?", (owner,match)).fetchone():
            raise ValueError("Pronostico già registrato")
        table,account=wallet(db,owner)
        balance=account["tokens"]
        if stake>balance or balance<MIN_BALANCE:
            raise ValueError("Token insufficienti")
        # A player may forecast their whole balance, even at 1 Token, but
        # the last Token is never debited. Record the actual debit separately.
        paid=min(stake,balance-MIN_BALANCE)
        if not db.execute(f"UPDATE {table} SET tokens=tokens-? WHERE id=? AND tokens>=? AND tokens-?>=?",
                          (paid,owner,stake,paid,MIN_BALANCE)).rowcount:
            raise ValueError("Token insufficienti")
        db.execute("""INSERT INTO predictions(owner,match,pick,stake,paid,odds,tick,created)
                    VALUES(?,?,?,?,?,?,?,?)""",
                   (owner,match,pick,stake,paid,odds,tick,int(time.time())))
    return prediction(owner,match)


def settle(match, winner=None):
    """Refund only debited Tokens; the protected reserve is never paid twice."""
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        rows=db.execute("SELECT * FROM predictions WHERE match=? AND status='pending'",(match,)).fetchall()
        for row in rows:
            status = "refunded" if winner not in ("A","B") else "won" if row["pick"]==winner else "lost"
            stake=row["stake"]
            paid=row["paid"] if row["paid"] is not None else stake
            if status=="refunded":
                due=paid
            elif status=="won":
                gross=stake*row["odds"]//100
                # A correct 1-Token forecast from the protected reserve must
                # make recovery possible even below ×2.00.
                if stake==1 and paid==0:
                    gross=max(gross,2)
                due=max(0,gross-(stake-paid))
            else:
                due=0
            table,account=wallet(db,row["owner"])
            balance=account["tokens"]
            payout=min(due,max(0,MAX_BALANCE-balance))
            # Balance is capped only for earnings; a stake already debited is always refunded.
            if status=="refunded":
                payout=due
            updated=db.execute("""UPDATE predictions SET status=?,payout=? WHERE owner=? AND match=? AND status='pending'""",
                               (status,payout,row["owner"],match))
            if updated.rowcount:
                db.execute(f"UPDATE {table} SET tokens=MAX(?,tokens+?) WHERE id=?", (MIN_BALANCE,payout,row["owner"]))
                db.execute("""DELETE FROM predictions WHERE owner=? AND status!='pending' AND match IN
                            (SELECT match FROM predictions WHERE owner=? AND status!='pending'
                             ORDER BY created DESC,rowid DESC LIMIT -1 OFFSET 100)""",(row["owner"],row["owner"]))
        prune_guests(db)


def recover_pending():
    with database() as db:
        matches=[row[0] for row in db.execute("SELECT DISTINCT match FROM predictions WHERE status='pending'")]
    for match in matches: settle(match)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        for table in ("profiles","guest_wallets"):
            db.execute(f"UPDATE {table} SET tokens=? WHERE tokens<?",(MIN_BALANCE,MIN_BALANCE))


def credit_reward(db,owner,opponent,match,day,desired,only_reserve=False):
    try:
        table,account=wallet(db,owner)
    except ValueError:
        return
    if only_reserve and account["tokens"]!=MIN_BALANCE:return
    earned=db.execute("SELECT COALESCE(SUM(amount),0) FROM token_rewards WHERE owner=? AND day=?",
                      (owner,day)).fetchone()[0]
    amount=min(desired,DAILY_REWARD_LIMIT-earned,max(0,MAX_BALANCE-account["tokens"]))
    if amount<=0:return
    result=db.execute("INSERT OR IGNORE INTO token_rewards VALUES(?,?,?,?,?)",(owner,opponent,day,match,amount))
    if result.rowcount:
        db.execute(f"UPDATE {table} SET tokens=tokens+? WHERE id=?",(amount,owner))


def reward(db,match,players,replay):
    """Bounded daily awards for genuine online play; no reward for exhibitions or errors."""
    a,b=players
    owners=[p.profile or p.identity for p in players]
    if not all(owners) or owners[0]==owners[1] or (a.actor and a.actor==b.actor):
        return
    frames=replay["frames"];final=frames[-1]
    if final.get("finish_reason") not in ("ko","doppio_ko","tempo_scaduto") or final["tick"]<150:
        return
    if not all(any("fuoco" in f["bots"][i].get("moves",[]) for f in frames) for i in range(2)):
        return
    if all(bot["hp"]==100 for bot in final["bots"]):return
    day=datetime.now(UTC).date().isoformat()
    for i,owner in enumerate(owners):
        credit_reward(db,owner,owners[1-i],match,day,3 if final["winner"]=="AB"[i] else 1)


def award_match(match,players,replay,mode):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if mode=="online":
            reward(db,match,players,replay)
        elif mode=="allenamento" and players[0].identity and not players[1].identity:
            # At the protected reserve, a genuinely active free training can restore 5,
            # at most once per UTC day. The standard component is never locked.
            frames=replay["frames"];last=frames[-1]
            if last.get("finish_reason") in ("ko","doppio_ko","tempo_scaduto") and last["tick"]>=150:
                xs=[f["bots"][0]["x"] for f in frames]
                if max(xs)-min(xs)>=20 and any(
                    any(move in ("salto","fuoco") for move in f["bots"][0].get("moves",[])) for f in frames
                ):
                    owner=players[0].profile or players[0].identity
                    credit_reward(db,owner,"training",match,datetime.now(UTC).date().isoformat(),5,only_reserve=True)
        db.execute("DELETE FROM token_rewards WHERE day < date('now','-7 days')")
