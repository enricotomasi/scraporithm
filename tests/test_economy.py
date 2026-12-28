import concurrent.futures
import sqlite3
import time

import pytest

from server.economy import accept, settle, prediction, recover_pending, prune_guests, reward
from server.storage import database, initialize
from server.matches import Player


@pytest.fixture
def db_path(tmp_path,monkeypatch):
    path=tmp_path/"wallet.sqlite3"
    monkeypatch.setenv("SCRAP_DB",str(path))
    initialize()
    return path


def test_migration_once_preserves_existing_points(tmp_path,monkeypatch):
    path=tmp_path/"legacy.sqlite3"
    monkeypatch.setenv("SCRAP_DB",str(path))
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE profiles(id TEXT PRIMARY KEY,name TEXT UNIQUE,password TEXT,
                    points INTEGER DEFAULT 0,unlocked TEXT NOT NULL DEFAULT '["standard"]')""")
        db.execute("INSERT INTO profiles VALUES('old','old','pw',7,'[\"standard\",\"rapida\"]')")
    initialize();initialize()
    with database() as db:
        row=db.execute("SELECT * FROM profiles").fetchone()
        assert row["tokens"]==107 and row["points"]==7 and "rapida" in row["unlocked"]
        # The v0.4 positional four-column session INSERT remains valid,
        # so a code-only rollback does not break login or guest access.
        db.execute("INSERT INTO sessions VALUES('legacy-session','legacy-guest',NULL,?)",(int(time.time())+600,))
    initialize()
    with database() as db:
        assert db.execute("SELECT tokens FROM guest_wallets WHERE id='legacy-guest'").fetchone()[0]==100


def test_atomic_debit_locked_odds_and_idempotent_settlement(db_path):
    with database() as db:
        db.execute("INSERT INTO profiles(id,name,password) VALUES('a','a','pw')")
    def submit():
        try:
            return accept("a","match","A",25,190,10)
        except ValueError:
            return None
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(lambda _:submit(),range(8)))
    assert sum(x is not None for x in results)==1
    assert prediction("a","match")["tokens"]==75
    settle("match","A");settle("match","B")
    current=prediction("a","match")
    assert current["tokens"]==122
    assert current["prediction"]["status"]=="won" and current["prediction"]["payout"]==47
    with pytest.raises(ValueError): accept("a","match","B",1,200,11)
    with pytest.raises(ValueError): accept("a","new","A",26,200,11)


def test_refund_draw_restart_and_guest_expiry(db_path):
    with database() as db:
        db.execute("INSERT INTO guest_wallets(id) VALUES('guest')")
        db.execute("INSERT INTO sessions(token,guest,profile,expires) VALUES('session','guest',NULL,?)",
                   (int(time.time())+600,))
    accept("guest","draw","B",25,205,0);settle("draw","pareggio")
    assert prediction("guest","draw")["tokens"]==100
    accept("guest","restart","A",20,340,0);recover_pending();recover_pending()
    assert prediction("guest","restart")["tokens"]==100
    accept("guest","orphan","A",25,190,0)
    with database() as db:
        db.execute("UPDATE sessions SET expires=0")
        prune_guests(db)
        assert db.execute("SELECT COUNT(*) FROM guest_wallets").fetchone()[0]==1
    settle("orphan")
    with database() as db:
        assert db.execute("SELECT COUNT(*) FROM guest_wallets").fetchone()[0]==0
        assert db.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]==0


def test_reward_cap_and_non_interactive_matches(db_path):
    with database() as db:
        names=['a']+[f'b{i}' for i in range(8)]
        db.executemany("INSERT INTO profiles(id,name,password) VALUES(?,?, 'pw')",[(x,x) for x in names])
        a=Player('a','a','',('standard',))
        bots=[{"hp":100,"moves":["fuoco"]},{"hp":0,"moves":["fuoco"]}]
        replay={"frames":[{"bots":bots,"tick":160,"winner":"A","finish_reason":"ko"}]}
        for i in range(8):
            b=Player(names[i+1],names[i+1],'',('standard',))
            reward(db,str(i),(a,b),replay)
            reward(db,str(i)+'duplicate',(a,b),replay)
        assert db.execute("SELECT tokens FROM profiles WHERE id='a'").fetchone()[0]==110
        assert db.execute("SELECT tokens FROM profiles WHERE id='b0'").fetchone()[0]==101
        replay["frames"][0]["finish_reason"]="errore_script"
        reward(db,"error",(a,Player("b7","b7","",("standard",))),replay)
        assert db.execute("SELECT tokens FROM profiles WHERE id='a'").fetchone()[0]==110


def test_reserve_training_recovery_once_daily(db_path):
    from server.economy import award_match
    with database() as db:
        db.execute("INSERT INTO guest_wallets(id,tokens) VALUES('g',1)")
    players=(Player("g",None,"",("standard",)),Player("",None,"",("standard",)))
    frames=[{"bots":[{"x":64,"moves":[]},{"x":896,"moves":[]}],"tick":0},
            {"bots":[{"x":160,"moves":["salto"]},{"x":800,"moves":[]}],"tick":180,
             "winner":"pareggio","finish_reason":"tempo_scaduto"}]
    replay={"frames":frames}
    award_match("first",players,replay,"allenamento")
    with database() as db:
        assert db.execute("SELECT tokens FROM guest_wallets WHERE id='g'").fetchone()[0]==6
        db.execute("UPDATE guest_wallets SET tokens=1 WHERE id='g'")
    award_match("repeat",players,replay,"allenamento")
    with database() as db:
        assert db.execute("SELECT tokens FROM guest_wallets WHERE id='g'").fetchone()[0]==1


def test_dynamic_quote_uses_observable_state_and_closes_late():
    from server.economy import quote
    from engine.game import Game
    g=Game(8,[("standard",)]*2,60)
    initial=quote(g.frame())
    assert initial["odds"]=={"A":190,"B":190} and initial["open"]
    g.bots[0].hp=40
    changed=quote(g.frame())
    assert changed["odds"]["A"]>initial["odds"]["A"]
    assert changed["odds"]["B"]<initial["odds"]["B"]
    g.bots[0].memory["secret"]="never in public quote"
    assert quote(g.frame())==changed
    g.tick=g.end-9*30
    assert not quote(g.frame())["open"]


def test_protected_last_token_loss_refund_win_and_full_balance(db_path):
    with database() as db:
        db.execute("INSERT INTO profiles(id,name,password,tokens) VALUES('reserve','reserve','pw',3)")
    first=accept("reserve","loss","A",3,190,1)
    assert first["tokens"]==1 and first["prediction"]["paid"]==2
    settle("loss","B")
    assert prediction("reserve","loss")["tokens"]==1
    assert prediction("reserve","loss")["prediction"]["payout"]==0

    with pytest.raises(ValueError):accept("reserve","too_big","A",2,190,1)
    draw=accept("reserve","draw","B",1,115,2)
    assert draw["tokens"]==1 and draw["prediction"]["paid"]==0
    settle("draw","pareggio");settle("draw","pareggio")
    assert prediction("reserve","draw")["tokens"]==1
    assert prediction("reserve","draw")["prediction"]["payout"]==0

    accept("reserve","restart","A",1,190,3)
    recover_pending();recover_pending()
    assert prediction("reserve","restart")["tokens"]==1
    assert prediction("reserve","restart")["prediction"]["status"]=="refunded"

    accept("reserve","win","A",1,115,4)
    settle("win","A");settle("win","A")
    win=prediction("reserve","win")
    assert win["tokens"]==2 and win["prediction"]["payout"]==1

    # Whole-balance win credits gross minus the protected, non-debited Token.
    accept("reserve","whole","A",2,250,5)
    settle("whole","A")
    assert prediction("reserve","whole")["tokens"]==5
    assert prediction("reserve","whole")["prediction"]["payout"]==4

    cancel=accept("reserve","cancel","B",5,190,6)
    assert cancel["tokens"]==1 and cancel["prediction"]["paid"]==4
    settle("cancel");settle("cancel")
    assert prediction("reserve","cancel")["tokens"]==5
    assert prediction("reserve","cancel")["prediction"]["payout"]==4


def test_concurrent_protected_forecast_cannot_duplicate(db_path):
    with database() as db:
        db.execute("INSERT INTO profiles(id,name,password,tokens) VALUES('one','one','pw',1)")
    def submit():
        try:return accept("one","same","A",1,190,0)
        except ValueError:return None
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(lambda _:submit(),range(8)))
    assert sum(x is not None for x in results)==1
    assert prediction("one","same")["tokens"]==1
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _:settle("same","A"),range(8)))
    assert prediction("one","same")["tokens"]==2


def test_legacy_zero_wallets_and_pending_stake_migrate_once(db_path):
    # Recreate the 0.5.0 prediction layout: all old stakes were fully paid.
    with database() as db:
        db.execute("ALTER TABLE predictions DROP COLUMN paid")
        db.executemany("INSERT INTO profiles(id,name,password,tokens) VALUES(?,?, 'pw',0)",
                       [('empty','empty'),('pending','pending')])
        db.execute("INSERT INTO guest_wallets(id,tokens) VALUES('g0',0)")
        db.execute("INSERT INTO sessions VALUES('g0session','g0',NULL,?)",(int(time.time())+600,))
        db.execute("""INSERT INTO predictions(owner,match,pick,stake,odds,tick,created)
                    VALUES('pending','legacy','A',5,190,0,?)""",(int(time.time()),))
    initialize()
    recover_pending()
    assert prediction("empty","none")["tokens"]==1
    assert prediction("g0","none")["tokens"]==1
    legacy=prediction("pending","legacy")
    assert legacy["tokens"]==5 and legacy["prediction"]["paid"]==5
    assert legacy["prediction"]["payout"]==5
    initialize();recover_pending()
    assert prediction("empty","none")["tokens"]==1
    assert prediction("pending","legacy")["tokens"]==5
    # 0.5.0 code after a rollback omits the nullable paid column; the
    # next startup must interpret it as a full legacy debit, not protected.
    with database() as db:
        db.execute("UPDATE profiles SET tokens=0 WHERE id='pending'")
        db.execute("""INSERT INTO predictions(owner,match,pick,stake,odds,tick,created)
                    VALUES('pending','rollback','B',5,190,0,?)""",(int(time.time()),))
    initialize();recover_pending()
    assert prediction("pending","rollback")["tokens"]==5
    assert prediction("pending","rollback")["prediction"]["paid"]==5
