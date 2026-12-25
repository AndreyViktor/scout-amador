from scout_amador.pipeline.stage import read_table


def test_doubts_that_could_change_the_most_events_come_first(video, tmp_path, monkeypatch):
    from test_linking_stage import SceneWithBall, run_ball_scene

    runs = run_ball_scene(video, tmp_path, monkeypatch, SceneWithBall([100.0], [50.0, 150.0]))
    queue = read_table(runs["review"], "review_queue")
    assert [(r["kind"], r["tracklets"]) for r in queue.to_dicts()] == [
        ("event", "P0->P1"),
        ("id_switch", "0->1"),
        ("short_track", "1"),
        ("short_track", "0"),
        ("id_switch", "0->2"),
        ("short_track", "2"),
    ]
    assert all(queue["why"].str.len_chars() > 0)
