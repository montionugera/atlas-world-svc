//! F-391: the clover-south-gate room runs live with its two authored mob types, and a player
//! can damage, kill and see each type respawn.

use bevy_ecs::prelude::*;
use server_rs::content::map::{room_id_for, ROOM_IDS};
use server_rs::ecs::components::{EntityId, Health, MobSpawnAnchor, MobTag, Position};
use server_rs::net::ClientPacket;
use server_rs::protocol::{fnv1a_32, serialize_client_input, GameEventKind};
use server_rs::simulation::AtlasSimulation;

const ROOM: &str = "clover-south-gate";
const PUFF: &str = "mob-warm-soot-puff";
const BEETLE: &str = "mob-clover-dew-beetle";

fn room() -> AtlasSimulation {
    AtlasSimulation::from_generated_region(ROOM, 0xc10e).expect("clover room")
}

fn mobs(sim: &mut AtlasSimulation) -> Vec<(Entity, String, String, Position)> {
    let mut q = sim
        .world
        .query_filtered::<(Entity, &EntityId, &MobSpawnAnchor, &Position), With<MobTag>>();
    q.iter(&sim.world)
        .map(|(e, id, a, p)| (e, id.0.clone(), a.mob_id.clone(), *p))
        .collect()
}

fn count(sim: &mut AtlasSimulation, mob_id: &str) -> usize {
    mobs(sim).iter().filter(|m| m.2 == mob_id).count()
}

fn attack(session: &str) -> ClientPacket {
    ClientPacket {
        session_id: session.to_string(),
        room_id: ROOM.to_string(),
        payload: serialize_client_input(1, 0.0, 0.0, true, 0, 0),
    }
}

#[test]
fn clover_room_is_registered_and_spawns_only_its_two_mob_types() {
    assert!(ROOM_IDS.contains(&ROOM));
    assert_eq!(room_id_for(ROOM), ROOM);
    let mut sim = room();
    assert_eq!(sim.map_id, ROOM);
    assert_eq!((sim.arena_width, sim.arena_height), (140.0, 140.0));
    assert_eq!(count(&mut sim, PUFF), 4);
    assert_eq!(count(&mut sim, BEETLE), 9);
    assert_eq!(mobs(&mut sim).len(), 13);
}

#[test]
fn each_clover_mob_type_takes_damage_dies_and_respawns() {
    for mob_type in [PUFF, BEETLE] {
        let mut sim = room();
        let before = count(&mut sim, mob_type);
        let (mob, id, _, p) = mobs(&mut sim)
            .into_iter()
            .find(|m| m.2 == mob_type)
            .unwrap();
        let player = sim.spawn_player_avatar("p1", p.x + 1.5, p.y);
        sim.world.get_mut::<Health>(mob).unwrap().current = 1.0;

        let mut events = Vec::new();
        for _ in 0..10 {
            events.extend(sim.live_tick(&[attack("p1")], &[]).events);
        }
        let hit = events
            .iter()
            .find(|e| e.kind == GameEventKind::Hit && e.target_id == fnv1a_32(&id))
            .unwrap_or_else(|| panic!("{mob_type}: no player hit"));
        assert!(hit.amount > 0.0);
        assert!(
            events
                .iter()
                .any(|e| e.kind == GameEventKind::Kill && e.target_id == fnv1a_32(&id)),
            "{mob_type}: no kill event"
        );

        let removed = (0..40).any(|_| sim.live_tick(&[], &[]).removed_ids.contains(&fnv1a_32(&id)));
        assert!(removed, "{mob_type}: corpse never despawned");
        // The player auto-retaliates against aggroing mobs; remove it so only the respawn moves the count.
        sim.world.despawn(player);
        let after_kill = count(&mut sim, mob_type);
        assert!(after_kill < before);

        for _ in 0..140 {
            sim.live_tick(&[], &[]);
        }
        assert_eq!(
            count(&mut sim, mob_type),
            before,
            "{mob_type}: did not respawn"
        );
    }
}
