from types import SimpleNamespace

import pandas as pd
import pytest

from reed.swapping_data import build_scenarios_from_power_active


class Activity(dict):
    def __init__(self, activity_id, unit, exchanges=()):
        super().__init__(unit=unit)
        self.id = activity_id
        self._exchanges = exchanges

    def technosphere(self):
        return iter(self._exchanges)

    def rp_exchange(self):
        return SimpleNamespace(output=self)


class Exchange(dict):
    def __init__(self, activity, amount):
        super().__init__(amount=amount)
        self.input = activity


def sensor_totals():
    return pd.DataFrame(
        {"Power_Active": [1000.0], "hours": [2.0]},
        index=pd.MultiIndex.from_tuples(
            [("wwr", "event-1", "drilling")],
            names=["company", "event_id", "reed tool"],
        ),
    )


@pytest.mark.parametrize("reverse", [False, True])
def test_electricity_overrides_follow_existing_grid_links(reverse):
    de_grid = Activity(100, "TJ")
    gb_grid = Activity(200, "TJ")
    gb_tool = Activity(1, "hour", [Exchange(gb_grid, 0.00001)])
    de_tool = Activity(2, "hour", [Exchange(de_grid, 0.00002)])
    other_de_tool = Activity(3, "hour", [Exchange(de_grid, 0.0)])
    mass_tool = Activity(4, "kilogram", [Exchange(de_grid, 0.00003)])
    unlinked_tool = Activity(5, "hour")
    matches = [gb_tool, de_tool, other_de_tool, mass_tool, unlinked_tool, de_tool]
    if reverse:
        matches.reverse()

    scenario = build_scenarios_from_power_active(
        sensor_totals(), {"drilling": matches}, de_grid
    )

    assert list(scenario.index) == [(100, 2), (100, 3)]
    assert scenario["original"].tolist() == [0.00002, 0.0]
    # 1 kW for one operation-hour = 1 kWh = 3.6e-6 TJ.
    assert scenario["wwr_event-1"].tolist() == pytest.approx([3.6e-6, 3.6e-6])
    # Two hours consume 2 kWh; duration is applied by the consumer, not twice here.
    assert scenario.loc[(100, 2), "wwr_event-1"] * 2 == pytest.approx(7.2e-6)


def test_electricity_override_keeps_combined_baseline_for_duplicate_exchanges():
    grid = Activity(100, "TJ")
    tool = Activity(2, "hour", [Exchange(grid, 1e-6), Exchange(grid, 2e-6)])

    scenario = build_scenarios_from_power_active(
        sensor_totals(), {"drilling": [tool]}, grid
    )

    assert scenario.loc[(100, 2), "original"] == pytest.approx(3e-6)
    assert scenario.loc[(100, 2), "wwr_event-1"] == pytest.approx(3.6e-6)


def test_no_matching_grid_produces_empty_scenario():
    grid = Activity(100, "TJ")
    other_grid = Activity(200, "TJ")
    tool = Activity(2, "hour", [Exchange(other_grid, 1e-6)])

    scenario = build_scenarios_from_power_active(
        sensor_totals(), {"drilling": [tool], "absent": [tool]}, grid
    )

    assert scenario.empty
    assert scenario.index.names == ["product", "activity"]
    assert list(scenario.columns) == ["original", "wwr_event-1"]


def test_electricity_override_rejects_non_tj_market():
    with pytest.raises(ValueError, match="must use TJ"):
        build_scenarios_from_power_active(sensor_totals(), {}, Activity(100, "kWh"))
