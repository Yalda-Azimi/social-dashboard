from __future__ import annotations

from tests.conftest import auth_headers


def test_consultant_student_parent_chat_flow(client, seed):
    # Consultant starts chat with student
    c_headers, _ = auth_headers(client, "consultant@test.edu")
    student_id = str(seed["student"].id)
    parent_id = str(seed["parent"].id)

    created = client.post(
        "/api/v1/chat/conversations",
        headers=c_headers,
        json={"participant_id": student_id, "student_id": student_id},
    )
    assert created.status_code == 200, created.text
    convo = created.json()
    assert convo["participant_role"] == "student"

    sent = client.post(
        f"/api/v1/chat/conversations/{convo['id']}/messages",
        headers=c_headers,
        json={"body": "سلام، گزارش امروز را ثبت کن."},
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["is_mine"] is True

    # Student sees conversation and can reply
    s_headers, _ = auth_headers(client, "student@test.edu")
    listed = client.get("/api/v1/chat/conversations", headers=s_headers)
    assert listed.status_code == 200
    items = listed.json()
    assert any(i["id"] == convo["id"] and i["unread_count"] == 1 for i in items)

    msgs = client.get(f"/api/v1/chat/conversations/{convo['id']}/messages", headers=s_headers)
    assert msgs.status_code == 200
    assert len(msgs.json()) == 1
    assert msgs.json()[0]["body"].startswith("سلام")

    reply = client.post(
        f"/api/v1/chat/conversations/{convo['id']}/messages",
        headers=s_headers,
        json={"body": "باشه، چشم."},
    )
    assert reply.status_code == 200

    # Parent can start/get conversation with consultant for linked student
    p_headers, _ = auth_headers(client, "parent@test.edu")
    p_started = client.post(
        "/api/v1/chat/conversations/start",
        headers=p_headers,
        params={"student_id": student_id},
    )
    assert p_started.status_code == 200, p_started.text
    p_convo = p_started.json()
    assert p_convo["participant_role"] == "parent"
    assert p_convo["student"]["id"] == student_id

    p_send = client.post(
        f"/api/v1/chat/conversations/{p_convo['id']}/messages",
        headers=p_headers,
        json={"body": "سلام، وقت تماس دارید؟"},
    )
    assert p_send.status_code == 200, p_send.text

    # Consultant sees both conversations
    c_list = client.get("/api/v1/chat/conversations", headers=c_headers)
    assert c_list.status_code == 200
    ids = {i["id"] for i in c_list.json()}
    assert convo["id"] in ids
    assert p_convo["id"] in ids


def test_chat_access_control(client, seed):
    # outsider student cannot read other's conversation
    c_headers, _ = auth_headers(client, "consultant@test.edu")
    student_id = str(seed["student"].id)
    created = client.post(
        "/api/v1/chat/conversations",
        headers=c_headers,
        json={"participant_id": student_id, "student_id": student_id},
    )
    convo_id = created.json()["id"]

    # student2 not participant
    s2_headers, _ = auth_headers(client, "student2@test.edu")
    res = client.get(f"/api/v1/chat/conversations/{convo_id}/messages", headers=s2_headers)
    assert res.status_code == 403
