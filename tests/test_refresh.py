"""Accounts updates never lose data, and due checks are found."""
import duckdb
import pytest

from quantin import core, refresh


def _db(path, rows):
    c = duckdb.connect(str(path)); c.execute("CREATE TABLE facts (cik BIGINT, v DOUBLE)"); c.executemany("INSERT INTO facts VALUES (?, ?)", rows); c.close()


def test_new_facts_replace_old_only_when_complete(tmp_path):
    old = [(k % 50, 1.0) for k in range(1000)]
    _db(tmp_path / "main.db", old); _db(tmp_path / "good.db", old + [(99, 2.0)]); _db(tmp_path / "short.db", old[:900])
    read = lambda: duckdb.connect(str(tmp_path / "main.db")).execute("SELECT count(*), max(v) FROM facts").fetchall()[0]
    with pytest.raises(RuntimeError): refresh.swap_facts(tmp_path / "short.db", str(tmp_path / "main.db"))
    assert read() == (1000, 1.0)
    assert refresh.swap_facts(tmp_path / "good.db", str(tmp_path / "main.db")) == 1001 and read() == (1001, 2.0)


def test_a_check_is_due_once_its_day_has_passed_and_has_a_price(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "SCREENS", tmp_path)
    for y in range(2012, 2027):
        for md in ("03-31", "09-30"): (tmp_path / f"{y}-{md}").mkdir(); (tmp_path / f"{y}-{md}" / "key.csv").write_text("x")
    monkeypatch.setattr(core, "latest_price_date", lambda: "2027-04-01")
    assert refresh.checks_due("2027-03-31") == [] and refresh.checks_due("2027-04-02") == ["2027-03-31"]
    monkeypatch.setattr(core, "latest_price_date", lambda: "2027-03-30")
    assert refresh.checks_due("2027-04-02") == []


def test_record_commits_without_a_git_name_and_says_why_it_fails(tmp_path, monkeypatch):
    """On 30 Dec 2026 the nightly commit failed silently: git had no name set and could not guess one on that network."""
    import subprocess
    from quantin import record
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null"); monkeypatch.setenv("GIT_CONFIG_SYSTEM", "/dev/null"); g = lambda *a: subprocess.run(["git", "-C", str(tmp_path), *a], capture_output=True, text=True, check=True).stdout
    g("init", "-q"); (tmp_path / "paper").mkdir(); (tmp_path / "paper/a").write_text("1"); g("add", "."); g("-c", "user.name=Sid", "-c", "user.email=s@x.y", "commit", "-qm", "first"); g("config", "user.useConfigOnly", "true")
    assert record.commit(["paper", "lab"], "again", tmp_path) == "nothing new"
    (tmp_path / "paper/a").write_text("2"); (tmp_path / "other").write_text("mine"); g("add", "other")
    assert record.commit(["paper", "lab"], "again", tmp_path) == "committed" and g("log", "-1", "--format=%an %s").strip() == "Sid again" and "other" in g("status", "--short")
    (tmp_path / "paper/a").write_text("3"); (tmp_path / ".git/index.lock").write_text(""); assert record.commit(["paper"], "x", tmp_path).startswith("failed: ")


def test_investor_filings_fall_due_47_days_after_the_quarter(tmp_path, monkeypatch):
    import duckdb
    from quantin import refresh
    monkeypatch.chdir(tmp_path); (tmp_path / "data").mkdir(); mk = lambda name, rows: duckdb.connect().execute(f"COPY (SELECT * FROM (VALUES {rows}) t(investor, period)) TO 'data/{name}_quarters.parquet' (FORMAT PARQUET)")
    assert refresh.investors_due("2027-02-20") is None                                                                    # no ledger, nothing to do
    mk("ledger80", "('A', DATE '2026-09-30')"); assert refresh.investors_due("2027-02-15") is None and refresh.investors_due("2027-02-16") == "2026-12-31" and refresh.investors_due("2027-03-31") == "2026-12-31"
    mk("ledger80", "('A', DATE '2026-12-31')"); assert refresh.investors_due("2027-03-31") is None and refresh.investors_due("2027-05-17") == "2027-03-31"


def test_research_download_runs_until_finished_and_never_breaks_the_refresh(tmp_path, monkeypatch):
    from quantin import refresh
    monkeypatch.chdir(tmp_path); (tmp_path / "logs").mkdir(); said, calls = [], []; monkeypatch.setattr(refresh, "log", said.append); monkeypatch.setattr(refresh, "notify", lambda *a: None)
    def run(cmd, stdout=None, **k): calls.append(cmd); stdout.write("Stopped, out of time for tonight: 5 new reports\n")
    monkeypatch.setattr(refresh.subprocess, "run", run); refresh.research_jobs(); assert not calls                         # nothing asked for
    (tmp_path / "data/exam").mkdir(parents=True); (tmp_path / "data/exam/companies.csv").write_text("x"); refresh.research_jobs(); assert not calls                # the script isn't there
    (tmp_path / "research/exam").mkdir(parents=True); (tmp_path / "research/exam/fetch.py").write_text("x"); refresh.research_jobs(); assert calls[0][1:] == ["research/exam/fetch.py", "--minutes", "240"] and "Stopped" in said[-1]
    (tmp_path / "data/exam/fetch_done.txt").write_text("x"); refresh.research_jobs(); assert len(calls) == 1
    (tmp_path / "data/exam/fetch_done.txt").unlink(); monkeypatch.setattr(refresh.subprocess, "run", lambda *a, **k: 1 / 0); refresh.research_jobs(); assert "failed" in said[-1]
