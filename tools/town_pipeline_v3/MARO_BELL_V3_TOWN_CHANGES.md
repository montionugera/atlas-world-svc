# Maro Bell v3 town plan: what changed from v2.4

Plan: `game-client/assets/data/towns/maro_bell_v3_town.json`. Written by `tools/town_pipeline_v3/author_maro_town.py`. Districts drawn: harbor_gates, adventurers_guild, central_plaza, market_district, garden_park, crafting_quarter, hillside_residences, sanctuary_citadel.

Counts: 34 roads (6 stairs, 2 ramps), 20 courts, 4 gates, 54 lots (12 within 3 m of their v2.4 place, 42 moved, 2 removed), 3 beds, 2 tree pits, 8 trees. No stalls.

## Roads, courts, stairs, water

- road `plaza_crossing` removed: it existed to carry the slice route across the plaza; the plaza court carries it and the road would run through the fountain.
- court `microcase_house_yard` and mass `roof_microcase_lower_house` removed: slice-only micro-cases, not v2.4 lots.
- probe `sprint_off_the_ground_island_holding_forward` removed: the slice's ground island east of the avenue is continuous town ground here.
- slice lots are re-seated with every other lot: three of the five stood in the inner ring's path at radius 30.7 m.
- court `central_compass_plaza` split into `central_compass_plaza_w` and `_e` along x = 0 with a notch for the fountain: a mass may not stand on a walkable piece, and a court is one simple polygon.
- plaza rim cut flat at the royal stair foot (vertices 7 and 8), as the slice did at the north-west stair.
- fountain `Plaza_AstrolabeFountain`: octagon collider, radius 2.8 m, marked `structure` because it has no door.
- water `river_east_reach` and `river_west_reach` added from the v2.4 river polygon; the slice's `river_south_bend` is kept as drawn.
- road `avenue_west_market_bridge` now ends on `Gate_West_Bridge`; the bridge is its own road `bridge_west_river` on the gate's abutment.
- court `west_bank_landing` added: the west bridge ended in nothing in v2.4; it now lands on a far bank with open ground.
- road `market_lane` and court `market_court` added from the ring's south-west bend: the outer market and guild lots faced the removed rampart walk.
- road `avenue_east_gate_road` now ends on `Gate_East_Highway`, closed on its far side like the outer south gate.
- road `avenue_se_sakura_park` ended at nothing in v2.4; it now ends in court `se_cliff_overlook`. The v2.4 `stair_se_cliff_overlook` below it is dropped: it led down outside the town to nothing.
- road `south_dock_lane` and stair `stair_dock_south` added from the ring's south bend: the dock was unreachable in v2.4. `dock_south_harbor` keeps its v2.4 place and 1.2 m level, turned onto the lane's axis.
- road `avenue_nw_crafting` ended at nothing in v2.4; it now starts at the head of `stair_craft_nw_entry` and ends in court `craft_yard`.
- road `craft_lane` and court `craft_court` added from `ring_landing_w`: the outer crafting lots faced the removed rampart walk.
- stair `stair_ring_w_to_craft` moved to leave the west avenue square at the ring crossing and land on court `ring_landing_w`; the inner ring's north half now runs on the 8.4 m terrace (v2.4 drew the whole ring at 5.2 m through the terraces).
- road `avenue_royal_sanctuary` drawn at 5.2 m through two terraces in v2.4; it is now the 8.4 m run between `stair_sanctuary_royal_1` and `stair_sanctuary_royal_2`, and the upper stair starts past the ring crossing. It ends in court `sanctuary_court` at 12.4 m.
- stair `stair_ring_e_to_res` moved to leave the east avenue square at the ring crossing and land on court `ring_landing_e`.
- road `residence_lane` and court `residence_court` added: the hillside residences had no road in v2.4 (their doors faced the rampart walk).
- stair `stair_residence_ne_entry` removed: its landing would overlap the royal avenue's terrace run; the residences are reached by the ring from either side.
- road `ring_inner_avenue` is drawn as straight `ring_inner_*` roads between avenue crossings, with a square court at each bend that is not on an avenue (`ring_bend_*`), so every road end meets paving.
- road `ring_rampart_walk` removed: 3.4 m wide (under the 3.5 m minimum) and it crossed levels four times with no stair. Its lots are re-seated on the avenues, the inner ring and the new courts.
- city walls: only the straight stubs on each gate's anchors are drawn. The v2.4 wall arcs and 12 wall towers are not in this plan: a v3 wall starts on a gate stub anchor and is straight.
- ground walk `ground_east_riverbed_to_avenue` removed: a re-seated lot, bed or tree stands within 1.0 m of its line.

## Lots

Every lot is seated flush on a road side or court edge at its own level, door on that edge, at the free place nearest its v2.4 centre (1.6 m clear of other paving, 1.0 m of other masses, 3.0 m of water).

| Lot | District | Result | Detail |
|---|---|---|---|
| `Lot_Citadel_Cloister_E1` | sanctuary_citadel | moved | 4.8 m, door on `sanctuary_court` |
| `Lot_Citadel_Cloister_E2` | sanctuary_citadel | moved | 3.5 m, door on `sanctuary_court` |
| `Lot_Citadel_Cloister_W1` | sanctuary_citadel | moved | 4.5 m, door on `sanctuary_court` |
| `Lot_Citadel_Cloister_W2` | sanctuary_citadel | moved | 5.5 m, door on `sanctuary_court` |
| `Lot_Citadel_EastChapel` | sanctuary_citadel | moved | 5.0 m, door on `sanctuary_court` |
| `Lot_Citadel_WestChapel` | sanctuary_citadel | moved | 5.0 m, door on `sanctuary_court` |
| `Lot_Craft_Alchemy_In3` | crafting_quarter | moved | 24.5 m, door on `craft_lane` |
| `Lot_Craft_Depot_Out3` | crafting_quarter | moved | 10.7 m, door on `craft_court` |
| `Lot_Craft_Forge_In1` | crafting_quarter | moved | 28.9 m, door on `ring_inner_w_nw` |
| `Lot_Craft_Foundry_Out1` | crafting_quarter | moved | 7.4 m, door on `craft_yard` |
| `Lot_Craft_Kiln_Mid2` | crafting_quarter | moved | 5.4 m, door on `avenue_nw_crafting` |
| `Lot_Craft_Mill_Out2` | crafting_quarter | moved | 9.0 m, door on `craft_yard` |
| `Lot_Craft_Smelter_In2` | crafting_quarter | moved | 15.2 m, door on `ring_inner_w_nw` |
| `Lot_Craft_Smithy_Mid1` | crafting_quarter | moved | 3.8 m, door on `avenue_nw_crafting` |
| `Lot_Craft_Tannery_Mid3` | crafting_quarter | moved | 15.8 m, door on `craft_court` |
| `Lot_Guild_Armory_In2` | adventurers_guild | kept | 1.7 m, door on `avenue_south_main_gate` |
| `Lot_Guild_Barracks_SW` | adventurers_guild | kept | 1.3 m, door on `market_court` |
| `Lot_Guild_Gate_MidE` | adventurers_guild | kept | 1.6 m, door on `avenue_south_main_gate` |
| `Lot_Guild_Guard_W` | adventurers_guild | moved | 32.1 m, door on `south_dock_lane` |
| `Lot_Guild_HallAnnex_W` | adventurers_guild | moved | 22.1 m, door on `avenue_south_main_gate` |
| `Lot_Guild_Hall_Hero` | adventurers_guild | moved | 6.9 m, door on `avenue_south_main_gate` |
| `Lot_Guild_Stable_E` | adventurers_guild | moved | 13.2 m, door on `south_dock_lane` |
| `Lot_Guild_Tavern_In1` | adventurers_guild | kept | 2.1 m, door on `avenue_south_main_gate` |
| `Lot_Guild_Watch_S` | adventurers_guild | moved | 13.1 m, door on `avenue_south_main_gate` |
| `Lot_Market_Apoth_Out2` | market_district | kept | 0.7 m, door on `avenue_west_market_bridge` |
| `Lot_Market_Bakery_In1` | market_district | kept | 0.6 m, door on `avenue_west_market_bridge` |
| `Lot_Market_Bazaar_Out4` | market_district | moved | 17.8 m, door on `market_lane` |
| `Lot_Market_Cloth_Mid1` | market_district | moved | 8.3 m, door on `avenue_west_market_bridge` |
| `Lot_Market_Cobble_Out5` | market_district | removed | no free frontage at its level within 45 m |
| `Lot_Market_Grocer_Mid2` | market_district | moved | 14.5 m, door on `avenue_west_market_bridge` |
| `Lot_Market_Jewel_Mid4` | market_district | moved | 10.9 m, door on `market_court` |
| `Lot_Market_Merc_Out3` | market_district | moved | 21.9 m, door on `market_court` |
| `Lot_Market_Spice_In2` | market_district | moved | 17.8 m, door on `market_lane` |
| `Lot_Market_Tailor_Mid3` | market_district | kept | 0.1 m, door on `avenue_west_market_bridge` |
| `Lot_Market_Wine_Out1` | market_district | moved | 34.2 m, door on `avenue_west_market_bridge` |
| `Lot_Outer_Riverbank_Cottage` | harbor_gates | removed | no dry frontage at the 3.2 m forecourt level |
| `Lot_Park_Blossom_Out3` | garden_park | kept | 0.9 m, door on `south_dock_lane` |
| `Lot_Park_Breeze_Out1` | garden_park | moved | 5.3 m, door on `avenue_east_gate_road` |
| `Lot_Park_Corner_Out5` | garden_park | moved | 6.2 m, door on `se_cliff_overlook` |
| `Lot_Park_Cottage_Mid2` | garden_park | moved | 6.5 m, door on `ring_inner_e_se` |
| `Lot_Park_Florist_In2` | garden_park | kept | 2.6 m, door on `avenue_se_sakura_park` |
| `Lot_Park_Lantern_Out4` | garden_park | moved | 8.4 m, door on `avenue_se_sakura_park` |
| `Lot_Park_Manor_Mid3` | garden_park | moved | 4.9 m, door on `south_dock_lane` |
| `Lot_Park_Pavilion_Mid4` | garden_park | moved | 15.4 m, door on `avenue_se_sakura_park` |
| `Lot_Park_Teahouse_In1` | garden_park | kept | 2.6 m, door on `avenue_east_gate_road` |
| `Lot_Park_Terrace_Out2` | garden_park | moved | 13.1 m, door on `avenue_se_sakura_park` |
| `Lot_Park_Villa_Mid1` | garden_park | kept | 2.1 m, door on `avenue_east_gate_road` |
| `Lot_Res_Cottage_Mid3` | hillside_residences | moved | 27.0 m, door on `residence_court` |
| `Lot_Res_Gable_Out3` | hillside_residences | moved | 10.9 m, door on `residence_court` |
| `Lot_Res_Gatehouse_Out1` | hillside_residences | moved | 4.2 m, door on `avenue_east_gate_road` |
| `Lot_Res_GrandInn_In1` | hillside_residences | moved | 21.2 m, door on `residence_lane` |
| `Lot_Res_Inn_Mid2` | hillside_residences | moved | 3.7 m, door on `residence_lane` |
| `Lot_Res_Loft_Out2` | hillside_residences | kept | 1.4 m, door on `residence_lane` |
| `Lot_Res_Townhouse_In2` | hillside_residences | moved | 29.8 m, door on `residence_lane` |
| `Lot_Res_Villa_Mid1` | hillside_residences | moved | 4.5 m, door on `avenue_east_gate_road` |
| `Lot_Sanctuary_Cathedral` | sanctuary_citadel | moved | 5.5 m, door on `sanctuary_court` |
