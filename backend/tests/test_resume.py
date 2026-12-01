"""A page opened in the middle of a run starts listening at the current step, not at event 0."""
from app.agent import runs


def test_resume_point_follows_the_latest_step():
    run = runs.Run("r_resume", {"id": "c1", "workspace_id": "w1", "mode": "agent"}, {"id": "u1", "is_admin": 1}, None, None)
    run.emit("start", {"run_id": "r_resume"})
    for step in range(3):
        run.emit("step", {"step": step})
        for _ in range(50):
            run.emit("text", {"text": "x"})
    assert run.resume_seq == 103
    assert run.events[run.resume_seq]["type"] == "step" and run.events[run.resume_seq]["step"] == 2
    assert len(run.events) - run.resume_seq == 51
