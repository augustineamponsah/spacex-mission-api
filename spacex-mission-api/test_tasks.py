"""
test_tasks.py — unit tests for the Mission Task Manager API.

tested endpoints:
  POST   /tasks/               create task (basic, with SpaceX link, validation errors)
  GET    /tasks/               list tasks (empty, filters, pagination)
  GET    /tasks/{id}           fetch single task
  PATCH  /tasks/{id}           partial update, SpaceX link/unlink
  DELETE /tasks/{id}           delete task
  GET    /health               health endpoint
"""

from unittest.mock import AsyncMock, patch

FAKE_LAUNCH = {
    "flight_number": 42,
    "mission_name": "Starlink-13",
    "rocket": "Falcon 9",
    "launch_success": True,
    "upcoming": False,
    "launch_date_utc": "2020-09-03T12:46:00.000Z",
    "details": "Test launch",
    "launch_site": "KSC LC 39A",
    "links": {},
}


# POST /tasks/ 

class TestCreateTask:

    def test_creates_task_with_defaults(self, client):
        res = client.post("/tasks/", json={"title": "Review telemetry"})
        assert res.status_code == 201
        data = res.json()
        assert data["title"] == "Review telemetry"
        assert data["status"] == "pending"
        assert data["priority"] == "medium"
        assert data["spacex_flight_no"] is None
        assert data["spacex_mission"] is None
        assert "id" in data
        assert "created_at" in data

    def test_creates_task_all_fields(self, client):
        res = client.post("/tasks/", json={
            "title": "Full task",
            "description": "All fields set",
            "status": "in_progress",
            "priority": "high",
            "due_date": "2026-12-01",
        })
        assert res.status_code == 201
        data = res.json()
        assert data["status"] == "in_progress"
        assert data["priority"] == "high"
        assert data["due_date"] == "2026-12-01"

    def test_creates_task_with_spacex_link(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=FAKE_LAUNCH)):
            res = client.post("/tasks/", json={"title": "Monitor launch", "spacex_flight_no": 42})
        assert res.status_code == 201
        data = res.json()
        assert data["spacex_flight_no"] == 42
        assert data["spacex_mission"] == "Starlink-13"

    def test_returns_404_for_nonexistent_spacex_flight(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=None)):
            res = client.post("/tasks/", json={"title": "Ghost mission", "spacex_flight_no": 9999})
        assert res.status_code == 404

    def test_returns_502_when_spacex_api_is_down(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(side_effect=Exception("timeout"))):
            res = client.post("/tasks/", json={"title": "API down", "spacex_flight_no": 1})
        assert res.status_code == 502

    def test_rejects_invalid_status(self, client):
        res = client.post("/tasks/", json={"title": "Bad status", "status": "flying"})
        assert res.status_code == 422

    def test_rejects_invalid_priority(self, client):
        res = client.post("/tasks/", json={"title": "Bad priority", "priority": "urgent"})
        assert res.status_code == 422

    def test_rejects_empty_title(self, client):
        res = client.post("/tasks/", json={"title": ""})
        assert res.status_code == 422

    def test_rejects_missing_title(self, client):
        res = client.post("/tasks/", json={"description": "No title here"})
        assert res.status_code == 422


#  GET /tasks/ 

class TestListTasks:

    def test_returns_empty_list_initially(self, client):
        res = client.get("/tasks/")
        assert res.status_code == 200
        body = res.json()
        assert body["total"] == 0
        assert body["results"] == []

    def test_returns_all_created_tasks(self, client):
        client.post("/tasks/", json={"title": "Task A"})
        client.post("/tasks/", json={"title": "Task B"})
        res = client.get("/tasks/")
        assert res.json()["total"] == 2

    def test_filter_by_status(self, client):
        client.post("/tasks/", json={"title": "Pending",     "status": "pending"})
        client.post("/tasks/", json={"title": "Done",        "status": "done"})
        client.post("/tasks/", json={"title": "In Progress", "status": "in_progress"})
        res = client.get("/tasks/?status=done")
        body = res.json()
        assert body["total"] == 1
        assert body["results"][0]["status"] == "done"

    def test_filter_by_priority(self, client):
        client.post("/tasks/", json={"title": "High", "priority": "high"})
        client.post("/tasks/", json={"title": "Low",  "priority": "low"})
        res = client.get("/tasks/?priority=high")
        assert res.json()["total"] == 1
        assert res.json()["results"][0]["priority"] == "high"

    def test_filter_linked_to_spacex_true(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=FAKE_LAUNCH)):
            client.post("/tasks/", json={"title": "Linked", "spacex_flight_no": 42})
        client.post("/tasks/", json={"title": "Not linked"})
        res = client.get("/tasks/?linked_to_spacex=true")
        assert res.json()["total"] == 1
        assert res.json()["results"][0]["spacex_flight_no"] == 42

    def test_filter_linked_to_spacex_false(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=FAKE_LAUNCH)):
            client.post("/tasks/", json={"title": "Linked", "spacex_flight_no": 42})
        client.post("/tasks/", json={"title": "Not linked"})
        res = client.get("/tasks/?linked_to_spacex=false")
        assert res.json()["total"] == 1
        assert res.json()["results"][0]["spacex_flight_no"] is None

    def test_pagination_limit(self, client):
        for i in range(5):
            client.post("/tasks/", json={"title": f"Task {i}"})
        res = client.get("/tasks/?limit=3")
        assert len(res.json()["results"]) == 3
        assert res.json()["total"] == 5

    def test_pagination_offset(self, client):
        for i in range(4):
            client.post("/tasks/", json={"title": f"Task {i}"})
        page1 = client.get("/tasks/?limit=2&offset=0").json()["results"]
        page2 = client.get("/tasks/?limit=2&offset=2").json()["results"]
        ids1 = {t["id"] for t in page1}
        ids2 = {t["id"] for t in page2}
        assert ids1.isdisjoint(ids2)

    def test_response_includes_pagination_metadata(self, client):
        res = client.get("/tasks/?limit=10&offset=0")
        body = res.json()
        assert "total" in body
        assert "limit" in body
        assert "offset" in body
        assert body["limit"] == 10
        assert body["offset"] == 0


#  GET /tasks/{id}

class TestGetTask:

    def test_returns_correct_task(self, client):
        created = client.post("/tasks/", json={"title": "Find me"}).json()
        res = client.get(f"/tasks/{created['id']}")
        assert res.status_code == 200
        assert res.json()["title"] == "Find me"
        assert res.json()["id"] == created["id"]

    def test_returns_404_for_missing_task(self, client):
        res = client.get("/tasks/999999")
        assert res.status_code == 404

    def test_different_tasks_return_different_data(self, client):
        t1 = client.post("/tasks/", json={"title": "Alpha", "priority": "high"}).json()
        t2 = client.post("/tasks/", json={"title": "Beta",  "priority": "low"}).json()
        assert client.get(f"/tasks/{t1['id']}").json()["title"] == "Alpha"
        assert client.get(f"/tasks/{t2['id']}").json()["title"] == "Beta"


# PATCH /tasks/{id} 

class TestUpdateTask:

    def test_update_status(self, client):
        task = client.post("/tasks/", json={"title": "Update me"}).json()
        res = client.patch(f"/tasks/{task['id']}", json={"status": "done"})
        assert res.status_code == 200
        assert res.json()["status"] == "done"

    def test_update_title_only_leaves_other_fields_unchanged(self, client):
        task = client.post("/tasks/", json={"title": "Old", "priority": "high"}).json()
        res = client.patch(f"/tasks/{task['id']}", json={"title": "New"})
        assert res.json()["title"] == "New"
        assert res.json()["priority"] == "high"
        assert res.json()["status"] == "pending"

    def test_link_spacex_on_update(self, client):
        task = client.post("/tasks/", json={"title": "No launch yet"}).json()
        with patch("Spacex.get_launch", new=AsyncMock(return_value=FAKE_LAUNCH)):
            res = client.patch(f"/tasks/{task['id']}", json={"spacex_flight_no": 42})
        assert res.json()["spacex_flight_no"] == 42
        assert res.json()["spacex_mission"] == "Starlink-13"

    def test_unlink_spacex_sets_both_fields_to_null(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=FAKE_LAUNCH)):
            task = client.post("/tasks/", json={"title": "Linked", "spacex_flight_no": 42}).json()
        res = client.patch(f"/tasks/{task['id']}", json={"spacex_flight_no": None})
        assert res.json()["spacex_flight_no"] is None
        assert res.json()["spacex_mission"] is None

    def test_update_with_invalid_status_returns_422(self, client):
        task = client.post("/tasks/", json={"title": "Validate me"}).json()
        res = client.patch(f"/tasks/{task['id']}", json={"status": "launched"})
        assert res.status_code == 422

    def test_update_nonexistent_task_returns_404(self, client):
        res = client.patch("/tasks/999999", json={"status": "done"})
        assert res.status_code == 404

    def test_updated_at_changes_after_update(self, client):
        task = client.post("/tasks/", json={"title": "Timestamped"}).json()
        original_ts = task["updated_at"]
        updated = client.patch(f"/tasks/{task['id']}", json={"status": "done"}).json()
        assert updated["updated_at"] >= original_ts


#  DELETE /tasks/{id} 

class TestDeleteTask:

    def test_delete_returns_204(self, client):
        task = client.post("/tasks/", json={"title": "Delete me"}).json()
        res = client.delete(f"/tasks/{task['id']}")
        assert res.status_code == 204

    def test_deleted_task_is_gone(self, client):
        task = client.post("/tasks/", json={"title": "Gone soon"}).json()
        client.delete(f"/tasks/{task['id']}")
        assert client.get(f"/tasks/{task['id']}").status_code == 404

    def test_deleted_task_not_in_list(self, client):
        task = client.post("/tasks/", json={"title": "Remove from list"}).json()
        client.post("/tasks/", json={"title": "Keep this one"})
        client.delete(f"/tasks/{task['id']}")
        res = client.get("/tasks/")
        ids = [t["id"] for t in res.json()["results"]]
        assert task["id"] not in ids

    def test_delete_nonexistent_task_returns_404(self, client):
        res = client.delete("/tasks/999999")
        assert res.status_code == 404

    def test_double_delete_returns_404(self, client):
        task = client.post("/tasks/", json={"title": "Double delete"}).json()
        client.delete(f"/tasks/{task['id']}")
        res = client.delete(f"/tasks/{task['id']}")
        assert res.status_code == 404


#  POST /spacex/launches/{flight_number}/auto-tasks 

UPCOMING_LAUNCH = {**FAKE_LAUNCH, "upcoming": True, "launch_success": None}


class TestAutoGenerateTasks:

    def test_generates_5_past_mission_tasks(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=FAKE_LAUNCH)):
            res = client.post("/spacex/launches/42/auto-tasks")
        assert res.status_code == 201
        data = res.json()
        assert data["total"] == 5
        assert len(data["results"]) == 5

    def test_all_tasks_linked_to_flight(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=FAKE_LAUNCH)):
            res = client.post("/spacex/launches/42/auto-tasks")
        for task in res.json()["results"]:
            assert task["spacex_flight_no"] == 42
            assert task["spacex_mission"] == "Starlink-13"

    def test_all_tasks_start_as_pending(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=FAKE_LAUNCH)):
            res = client.post("/spacex/launches/42/auto-tasks")
        for task in res.json()["results"]:
            assert task["status"] == "pending"

    def test_past_launch_generates_analysis_checklist(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=FAKE_LAUNCH)):
            res = client.post("/spacex/launches/42/auto-tasks")
        titles = [t["title"] for t in res.json()["results"]]
        assert "Review telemetry data" in titles
        assert "Mission debrief" in titles
        assert "Inspect vehicle recovery" in titles

    def test_upcoming_launch_generates_prep_checklist(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=UPCOMING_LAUNCH)):
            res = client.post("/spacex/launches/99/auto-tasks")
        titles = [t["title"] for t in res.json()["results"]]
        assert "Pre-launch systems check" in titles
        assert "Range safety review" in titles
        assert "Coordinate launch window" in titles

    def test_tasks_appear_in_task_list_after_generation(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=FAKE_LAUNCH)):
            client.post("/spacex/launches/42/auto-tasks")
        res = client.get("/tasks/")
        assert res.json()["total"] == 5

    def test_returns_404_for_unknown_flight(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=None)):
            res = client.post("/spacex/launches/9999/auto-tasks")
        assert res.status_code == 404

    def test_returns_502_when_spacex_api_fails(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(side_effect=Exception("timeout"))):
            res = client.post("/spacex/launches/42/auto-tasks")
        assert res.status_code == 502

    def test_calling_twice_doubles_the_tasks(self, client):
        with patch("Spacex.get_launch", new=AsyncMock(return_value=FAKE_LAUNCH)):
            client.post("/spacex/launches/42/auto-tasks")
            client.post("/spacex/launches/42/auto-tasks")
        assert client.get("/tasks/").json()["total"] == 10


#  GET / health 

class TestHealth:

    def test_root_returns_ok(self, client):
        res = client.get("/")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"
        assert "/docs" in res.json()["docs"]
