import datetime as dt, os, tempfile

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "p.db")
os.environ.update(RAZORPAY_PAYOUT_MOCK="1", PAYOUT_PIN="1234", CLERK_JWT_KEY="", CLERK_JWKS_URL="", CLERK_PUBLISHABLE_KEY="", NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY="")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

import pytest
from fastapi.testclient import TestClient

import app as A


@pytest.fixture(scope="module")
def c():
    with TestClient(A.app) as c:
        yield c


def add(c, name="Lakshmi", salary=3000, bank=True):
    b = {"name": name, "phone": "9811111111", "role": "cook", "salary": salary}
    if bank:
        b.update(account_no="026291800001191", ifsc="YESB0000262")
    r = c.post("/employees", json=b)
    assert r.status_code == 200, r.text
    A.q("update employees set joined='2026-01-01' where id=?", (r.json()["id"],))  # so earlier months count too
    return r.json()["id"]


def test_validation(c):
    assert c.post("/employees", json={"name": "x", "phone": "12", "salary": 5}).status_code == 400
    assert c.post("/employees", json={"name": "x", "phone": "9811111111", "salary": 5, "account_no": "1", "ifsc": "bad"}).status_code == 400
    assert c.get("/employees?month=2026-13").status_code == 400


def test_attendance_flow(c):
    e = add(c)
    assert c.post(f"/employees/{e}/check-out").status_code == 400  # never checked in
    assert c.post(f"/employees/{e}/check-in").status_code == 200
    assert c.post(f"/employees/{e}/check-out").status_code == 200
    log = c.get(f"/employees/{e}/attendance").json()
    assert log[0]["status"] == "present" and log[0]["check_in"] and log[0]["check_out"]
    tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    assert c.post(f"/employees/{e}/attendance", json={"day": tomorrow, "status": "absent"}).status_code == 400
    assert c.post(f"/employees/{e}/attendance", json={"status": "nope"}).status_code == 400
    row = next(x for x in c.get("/employees").json() if x["id"] == e)
    assert row["today"]["status"] == "present"


def test_salary_is_prorated_for_absences():
    e = {"id": 999, "salary": 3000}
    assert A.salary_for(e, "2026-11") == (3000, 0)
    A.q("insert into employees(id,name,salary) values(999,'t',3000)")
    for d, st in (("2026-11-03", "absent"), ("2026-11-04", "half"), ("2026-11-05", "leave")):
        A.q("insert into attendance(employee_id,day,status) values(999,?,?)", (d, st))
    assert A.salary_for(e, "2026-11") == (round(3000 * 28.5 / 30), 1.5)  # leave is paid


def test_payroll_run_confirm_and_rerun(c):
    e = add(c, "Ravi", 6000)
    add(c, "NoBank", 4000, bank=False)
    r = c.post("/payroll/run", json={"month": "2026-10"}).json()
    names = {x["name"] for x in r["prepared"]}
    assert "Ravi" in names and {x["name"] for x in r["skipped"]} >= {"NoBank"}
    again = c.post("/payroll/run", json={"month": "2026-10"}).json()
    assert again["prepared"] == []  # idempotent
    pid = next(x["payout_id"] for x in r["prepared"] if x["name"] == "Ravi")
    assert c.post("/payouts/confirm", json={"payout_id": pid, "pin": "0000"}).status_code == 400
    assert c.post("/payouts/confirm", json={"payout_id": pid, "pin": "1234"}).json()["status"] == "success"
    rows = c.get("/payroll?month=2026-10").json()["rows"]
    assert next(x for x in rows if x["name"] == "Ravi")["status"] == "success"
    # a cancelled payout can be prepared again
    p2 = next(x["payout_id"] for x in r["prepared"] if x["name"] != "Ravi")
    c.post("/payouts/cancel", json={"payout_id": p2})
    assert c.post("/payroll/run", json={"month": "2026-10"}).json()["prepared"]


def test_payroll_limit_is_its_own_bucket(c, monkeypatch):
    monkeypatch.setattr(A, "PAYROLL_LIMIT", 1)
    add(c, "Big", 9000)
    r = c.post("/payroll/run", json={"month": "2026-09"}).json()
    assert any("limit" in x["why"] for x in r["skipped"])


def test_previous_month():
    assert A.previous_month(dt.date(2026, 1, 1)) == "2025-12"
    assert A.previous_month(dt.date(2026, 11, 1)) == "2026-10"
