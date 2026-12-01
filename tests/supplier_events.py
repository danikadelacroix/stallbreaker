def supplier_event(client, path, body):
    """Bind a test action to the request currently displayed on the job."""
    if "request_id" not in body:
        day = client.get("/api/day").json()
        request = next((p["request"] for o in day["orders"] if o["id"] == body["ro_id"]
                        for p in o["parts"] if p["part_id"] == body["part_id"]), None)
        identity = {"request_id": request["request_id"], "request_revision": request["revision"]} if request else {
            "request_id": "0" * 32, "request_revision": 1,
        }
        body = {**body, **identity}
    return client.post(path, json=body)
