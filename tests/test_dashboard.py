"""Automated API tests for the Live Interactive RTLForge Explorer Dashboard."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from rtlforge.dashboard import create_dashboard_app


def test_dashboard_routes_and_live_yosys_epoch(tmp_path: Path) -> None:
    telemetry_file = tmp_path / "dashboard_telemetry.json"
    app = create_dashboard_app(telemetry_path=telemetry_file)

    with TestClient(app) as client:
        # 1. Root HTML SPA
        r_index = client.get("/")
        assert r_index.status_code == 200
        assert "RTLForge Explorer" in r_index.text
        assert "/api/run-epoch" in r_index.text
        assert "Local · off-chain" in r_index.text
        assert "Proxy = gates × (1 + 0.15 × depth)" in r_index.text
        assert "On-Chain EMA" not in r_index.text

        # 2. Health endpoint
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"
        assert r_health.json()["epochs_loaded"] == 0

        # 3. Initial telemetry endpoint
        r_tel0 = client.get("/api/telemetry")
        assert r_tel0.status_code == 200
        assert r_tel0.json()["epochs"] == []

        # 4. Trigger real live epoch (btauth/1 + iverilog + yosys across 4 miners)
        r_run = client.post("/api/run-epoch", json={"family": "pid_datapath", "seed": "0xdash_test"})
        assert r_run.status_code == 200, r_run.text
        payload = r_run.json()
        ep = payload["epoch"]

        assert ep["family"] == "pid_datapath"
        assert ep["baseline_gate_count"] > 0
        assert ep["baseline_rtl"] and "module pid_datapath_e0" in ep["baseline_rtl"]
        assert len(ep["submissions"]) == 4

        by_uid = {s["uid"]: s for s in ep["submissions"]}
        # UID 0 (Evolutionary) & UID 1 (Optimized) pass and beat UID 2 (Baseline); UID 3 shares the optimized hash
        assert by_uid[0]["verification"]["passed"] is True
        assert by_uid[1]["verification"]["passed"] is True
        assert by_uid[2]["verification"]["passed"] is True
        assert by_uid[0]["verification"]["ppa_cost"] < by_uid[2]["verification"]["ppa_cost"]
        assert by_uid[0]["verification"]["ppa_cost"] < by_uid[1]["verification"]["ppa_cost"]
        assert by_uid[0]["verification"]["cell_counts"]
        assert by_uid[0]["rtl_code"] and "endmodule" in by_uid[0]["rtl_code"]
        assert by_uid[3]["raw_score"] == by_uid[1]["raw_score"] > 0
        assert payload["final_ema_weights"]["2"] == 0.0
        assert ep["sampled_vectors"] >= 4096
        assert "private_vectors" not in telemetry_file.read_text()

        # 5. Telemetry persists and is served cleanly on subsequent GET /api/telemetry
        assert telemetry_file.exists()
        r_tel1 = client.get("/api/telemetry")
        assert r_tel1.status_code == 200
        assert len(r_tel1.json()["epochs"]) == 1
