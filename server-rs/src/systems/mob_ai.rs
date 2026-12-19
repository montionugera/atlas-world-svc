use crate::ai::ThreatTable;
use crate::combat::{DamageType, Element};
use crate::content::map::TerrainZones;
use crate::core::clock::SimClock;
use crate::core::speed::{scaled_lifetime, scaled_speed};
use crate::ecs::components::{
    AiState, AttackFacingCone, CombatStats, ElementalAttributes, Health, MeleeSwing, MobAi,
    MobAttackAbility, MobWindupConfig, PlayerTag, Position, Projectile, StatusEffects, Velocity,
    KNOCKBACK_DECAY_PER_SEC, MELEE_SWING_SPEED,
};
use bevy_ecs::prelude::*;

// Melee swings are attacks, not movement: F-184 leaves their hitbox speed/lifetime unscaled.
const MELEE_SWING_LIFETIME: f32 = 0.2;
const MELEE_SWING_MIN_SPEED: f32 = 15.0;
const MELEE_ABILITY_LIFETIME: f32 = 0.25;

/// (speed, lifetime) of a mob ability projectile; only ranged ones follow the rescale.
fn ability_projectile_motion(ability: &MobAttackAbility) -> (f32, f32) {
    if ability.is_ranged {
        (
            ability.projectile_speed.max(scaled_speed(150.0)),
            scaled_lifetime(2.0),
        )
    } else {
        (
            ability.projectile_speed.max(MELEE_SWING_MIN_SPEED),
            MELEE_ABILITY_LIFETIME,
        )
    }
}

#[allow(clippy::too_many_arguments)]
fn spawn_mob_ability_projectile(
    commands: &mut Commands,
    mob_entity: Entity,
    target_entity: Entity,
    pos: Position,
    dir_x: f32,
    dir_y: f32,
    ability: &MobAttackAbility,
    attack_power: f32,
    mob_element: Element,
    facing_cone_cos: f32,
) {
    let cone = AttackFacingCone::new(pos, dir_x, dir_y, facing_cone_cos);
    let (speed, lifetime) = ability_projectile_motion(ability);
    let max_range = if ability.is_ranged {
        ability.max_range + 5.0
    } else {
        ability.max_range + 2.0
    };
    let mut spawned = commands.spawn((
        Projectile {
            owner: mob_entity,
            target: Some(target_entity),
            damage: (attack_power * ability.damage_multiplier).max(1.0),
            damage_type: DamageType::Physical,
            element: mob_element,
            speed,
            radius: ability.projectile_radius.max(0.6),
            max_range,
            traveled_distance: 0.0,
            lifetime,
            effects: ability.effects.clone(),
            is_player_projectile: false,
            aoe_radius: ability.aoe_radius,
            skill_id: Some(ability.id.clone()),
            detonated: false,
        },
        Position::new(pos.x, pos.y),
        Velocity::new(dir_x * speed, dir_y * speed),
        cone,
    ));
    if !ability.is_ranged {
        spawned.insert(MeleeSwing);
    }
}

#[allow(clippy::too_many_arguments)]
fn spawn_mob_attack_projectile(
    commands: &mut Commands,
    mob_entity: Entity,
    target_entity: Entity,
    pos: Position,
    dir_x: f32,
    dir_y: f32,
    is_ranged: bool,
    attack_range: f32,
    attack_power: f32,
    mob_element: Element,
    facing_cone_cos: f32,
) {
    let cone = AttackFacingCone::new(pos, dir_x, dir_y, facing_cone_cos);
    if is_ranged {
        let speed = scaled_speed(200.0);
        commands.spawn((
            Projectile {
                owner: mob_entity,
                target: Some(target_entity),
                damage: attack_power,
                damage_type: DamageType::Physical,
                element: mob_element,
                speed,
                radius: 0.8,
                max_range: attack_range + 5.0,
                traveled_distance: 0.0,
                lifetime: scaled_lifetime(2.0),
                effects: Vec::new(),
                is_player_projectile: false,
                aoe_radius: 0.0,
                skill_id: Some("spear".to_string()),
                detonated: false,
            },
            Position::new(pos.x, pos.y),
            Velocity::new(dir_x * speed, dir_y * speed),
            cone,
        ));
    } else {
        let speed = MELEE_SWING_SPEED;
        commands.spawn((
            Projectile {
                owner: mob_entity,
                target: Some(target_entity),
                damage: attack_power,
                damage_type: DamageType::Physical,
                element: mob_element,
                speed,
                radius: 1.2,
                max_range: attack_range + 2.0,
                traveled_distance: 0.0,
                lifetime: MELEE_SWING_LIFETIME,
                effects: Vec::new(),
                is_player_projectile: false,
                aoe_radius: 0.0,
                skill_id: None,
                detonated: false,
            },
            Position::new(pos.x, pos.y),
            Velocity::new(dir_x * speed, dir_y * speed),
            cone,
            MeleeSwing,
        ));
    }
}

#[allow(clippy::type_complexity)]
pub fn mob_ai_system(
    mut commands: Commands,
    clock: Res<SimClock>,
    terrain: Option<Res<TerrainZones>>,
    windup_cfg: Option<Res<MobWindupConfig>>,
    mut mobs: Query<(
        Entity,
        &Position,
        &mut Velocity,
        &mut MobAi,
        &mut ThreatTable,
        &mut CombatStats,
        &Health,
        Option<&ElementalAttributes>,
        Option<&StatusEffects>,
    )>,
    players: Query<(Entity, &Position, &Health, Has<PlayerTag>)>,
    toggles: Option<Res<crate::debug::DebugToggles>>,
) {
    if toggles.is_some_and(|t| t.mobs_paused) {
        for (_, _, mut vel, ..) in &mut mobs {
            *vel = Velocity::zero();
        }
        return;
    }
    let current_time = clock.current_time_seconds();
    let dt = clock.delta_seconds();

    for (
        mob_entity,
        pos,
        mut vel,
        mut mob_ai,
        mut threat,
        mut stats,
        health,
        opt_attrs,
        opt_status,
    ) in &mut mobs
    {
        if !health.is_alive {
            mob_ai.windup_timer = 0.0;
            continue;
        }

        if stats.cooldown_timer > 0.0 {
            stats.cooldown_timer = (stats.cooldown_timer - dt).max(0.0);
        }

        // If stunned, cancel wind-up and hold still
        if opt_status.is_some_and(|s| s.is_stunned()) {
            mob_ai.windup_timer = 0.0;
            vel.vx = 0.0;
            vel.vy = 0.0;
            continue;
        }

        // If knocked back from an attack, preserve knockback velocity (easing out) and skip AI override
        if opt_status.is_some_and(|s| s.is_knocked_back()) {
            let decay = (-KNOCKBACK_DECAY_PER_SEC * dt).exp();
            vel.vx *= decay;
            vel.vy *= decay;
            continue;
        }

        // Voluntary movement (chase, return home, wander) is scaled by the terrain underfoot.
        let move_speed = mob_ai.move_speed
            * terrain
                .as_ref()
                .map_or(1.0, |t| t.speed_multiplier_at(pos.x, pos.y));

        // Update threat table: if a top target exists, check if target is alive.
        let mut active_target: Option<(Entity, Position)> = None;
        while let Some(candidate) = threat.top_target(current_time) {
            match players.get(candidate) {
                Ok((_, target_pos, target_health, _)) if target_health.is_alive => {
                    active_target = Some((candidate, *target_pos));
                    break;
                }
                _ => {
                    threat.clear_target(candidate);
                }
            }
        }

        if active_target.is_none()
            && (mob_ai.state == AiState::Chase || mob_ai.state == AiState::Attack)
        {
            mob_ai.windup_timer = 0.0;
            mob_ai.state = AiState::ReturnHome;
        }

        // Proximity aggro (legacy ChaseBehavior detection): with no live target and not
        // walking home after a leash, threaten the nearest live player inside chase_range.
        if active_target.is_none() && mob_ai.state != AiState::ReturnHome {
            let range_sq = mob_ai.chase_range * mob_ai.chase_range;
            let mut nearest: Option<(Entity, Position, f32)> = None;
            for (p_entity, p_pos, p_health, is_player) in &players {
                if !is_player || !p_health.is_alive {
                    continue;
                }
                let d_sq = (p_pos.x - pos.x).powi(2) + (p_pos.y - pos.y).powi(2);
                if d_sq <= range_sq && nearest.is_none_or(|(_, _, best)| d_sq < best) {
                    nearest = Some((p_entity, *p_pos, d_sq));
                }
            }
            if let Some((p_entity, p_pos, _)) = nearest {
                threat.add_threat(p_entity, 1.0, current_time);
                active_target = Some((p_entity, p_pos));
            }
        }

        // Target died / despawned mid-chase: stop and walk home instead of drifting.
        if active_target.is_none() && matches!(mob_ai.state, AiState::Chase | AiState::Attack) {
            mob_ai.windup_timer = 0.0;
            mob_ai.state = AiState::ReturnHome;
        }

        if let Some((target_entity, target_pos)) = active_target {
            let home_dx = target_pos.x - mob_ai.home_pos.x;
            let home_dy = target_pos.y - mob_ai.home_pos.y;
            let dist_from_home = (home_dx * home_dx + home_dy * home_dy).sqrt();

            if dist_from_home > mob_ai.leash_distance {
                // Target leashed! Clear target from threat table, switch state = ReturnHome
                threat.clear_target(target_entity);
                mob_ai.windup_timer = 0.0;
                mob_ai.state = AiState::ReturnHome;
            } else {
                let dx = target_pos.x - pos.x;
                let dy = target_pos.y - pos.y;
                let dist = (dx * dx + dy * dy).sqrt();
                let mob_element = opt_attrs.map(|a| a.element).unwrap_or(Element::Neutral);
                let effective_windup = if mob_ai.windup_duration_sec > 0.0 {
                    mob_ai.windup_duration_sec
                } else {
                    windup_cfg.as_ref().map_or(0.0, |c| c.windup_duration_sec)
                };

                // Handle active pre-attack wind-up tell
                if mob_ai.windup_timer > 0.0 {
                    mob_ai.state = AiState::Attack;
                    vel.vx = 0.0;
                    vel.vy = 0.0;
                    mob_ai.windup_timer = (mob_ai.windup_timer - dt).max(0.0);

                    if mob_ai.windup_timer <= 0.0 {
                        // Wind-up completed! Commit cooldown and fire along the locked facing cone.
                        stats.cooldown_timer = stats.attack_cooldown;
                        let (locked_dx, locked_dy) = mob_ai.windup_facing;
                        let in_cone = mob_ai.is_in_facing_cone(*pos, target_pos);
                        let in_melee_reach = dist <= mob_ai.attack_range + 2.0;

                        if mob_ai.is_ranged || (in_cone && in_melee_reach) {
                            spawn_mob_attack_projectile(
                                &mut commands,
                                mob_entity,
                                target_entity,
                                *pos,
                                locked_dx,
                                locked_dy,
                                mob_ai.is_ranged,
                                mob_ai.attack_range,
                                stats.attack_power,
                                mob_element,
                                mob_ai.facing_cone_cos,
                            );
                        }
                    }
                    continue;
                }

                if dist <= mob_ai.attack_range {
                    mob_ai.state = AiState::Attack;
                    vel.vx = 0.0;
                    vel.vy = 0.0;

                    if stats.cooldown_timer <= 0.0 {
                        let dir_x = if dist > 0.001 { dx / dist } else { 1.0 };
                        let dir_y = if dist > 0.001 { dy / dist } else { 0.0 };
                        mob_ai.windup_facing = (dir_x, dir_y);

                        if effective_windup > 0.0 {
                            mob_ai.windup_duration_sec = effective_windup;
                            mob_ai.windup_timer = effective_windup;
                        } else {
                            stats.cooldown_timer = stats.attack_cooldown;
                            if let Some(ability) = mob_ai.select_ability_for_distance(dist).cloned()
                            {
                                mob_ai.last_used_ability = Some(ability.id.clone());
                                spawn_mob_ability_projectile(
                                    &mut commands,
                                    mob_entity,
                                    target_entity,
                                    *pos,
                                    dir_x,
                                    dir_y,
                                    &ability,
                                    stats.attack_power,
                                    mob_element,
                                    mob_ai.facing_cone_cos,
                                );
                            } else {
                                spawn_mob_attack_projectile(
                                    &mut commands,
                                    mob_entity,
                                    target_entity,
                                    *pos,
                                    dir_x,
                                    dir_y,
                                    mob_ai.is_ranged,
                                    mob_ai.attack_range,
                                    stats.attack_power,
                                    mob_element,
                                    mob_ai.facing_cone_cos,
                                );
                            }
                        }
                    }
                } else if dist <= mob_ai.chase_range {
                    mob_ai.state = AiState::Chase;
                    let dir_x = if dist > 0.001 { dx / dist } else { 0.0 };
                    let dir_y = if dist > 0.001 { dy / dist } else { 0.0 };
                    vel.vx = dir_x * move_speed;
                    vel.vy = dir_y * move_speed;
                } else {
                    // Outside chase range: clear target, switch to ReturnHome
                    threat.clear_target(target_entity);
                    mob_ai.state = AiState::ReturnHome;
                }
            }
        }

        // If returning home or idling/wandering
        if mob_ai.state == AiState::ReturnHome {
            let home_dx = mob_ai.home_pos.x - pos.x;
            let home_dy = mob_ai.home_pos.y - pos.y;
            let home_dist = (home_dx * home_dx + home_dy * home_dy).sqrt();

            if home_dist <= 1.0 {
                mob_ai.state = AiState::Idle;
                vel.vx = 0.0;
                vel.vy = 0.0;
            } else {
                let dir_x = home_dx / home_dist;
                let dir_y = home_dy / home_dist;
                let return_speed = move_speed;
                vel.vx = dir_x * return_speed;
                vel.vy = dir_y * return_speed;
            }
        } else if mob_ai.state == AiState::Idle || mob_ai.state == AiState::Wander {
            mob_ai.wander_timer -= dt;
            if mob_ai.wander_timer <= 0.0 {
                if mob_ai.state == AiState::Idle {
                    mob_ai.state = AiState::Wander;
                    mob_ai.wander_timer = 2.0;
                    let offset_angle = (clock.current_time_seconds() * 1.5
                        + (mob_entity.to_bits() % 1000) as f32)
                        .sin()
                        * std::f32::consts::PI;
                    let offset_dist = 2.5;
                    mob_ai.wander_target = Position::new(
                        mob_ai.home_pos.x + offset_angle.cos() * offset_dist,
                        mob_ai.home_pos.y + offset_angle.sin() * offset_dist,
                    );
                } else {
                    mob_ai.state = AiState::Idle;
                    mob_ai.wander_timer = 2.0;
                    vel.vx = 0.0;
                    vel.vy = 0.0;
                }
            }

            if mob_ai.state == AiState::Wander {
                let wdx = mob_ai.wander_target.x - pos.x;
                let wdy = mob_ai.wander_target.y - pos.y;
                let wdist = (wdx * wdx + wdy * wdy).sqrt();

                if wdist <= 0.5 {
                    mob_ai.state = AiState::Idle;
                    vel.vx = 0.0;
                    vel.vy = 0.0;
                } else {
                    // Legacy WanderBehavior strolls below full speed; half move speed.
                    let wander_speed = move_speed * 0.5;
                    vel.vx = (wdx / wdist) * wander_speed;
                    vel.vy = (wdy / wdist) * wander_speed;
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn melee_swing_keeps_pre_f184_speed_and_lifetime() {
        let melee = MobAttackAbility::melee_cleave(4.0);
        assert_eq!(melee.projectile_speed, 40.0);
        assert_eq!(ability_projectile_motion(&melee), (40.0, 0.25));
        let ranged = MobAttackAbility::ranged_bolt(0.0, 20.0);
        assert_eq!(
            ability_projectile_motion(&ranged),
            (scaled_speed(220.0), scaled_lifetime(2.0))
        );
        assert_eq!(MELEE_SWING_LIFETIME, 0.2);
        assert_eq!(MELEE_SWING_SPEED, 40.0);
    }

    #[test]
    fn test_mob_ai_idle_to_chase() {
        let mut world = World::new();
        let clock = SimClock::default();
        world.insert_resource(clock);

        let mob = world
            .spawn((
                Position::new(0.0, 0.0),
                Velocity::zero(),
                MobAi::new(Position::new(0.0, 0.0), 20.0, 2.0, false),
                ThreatTable::new(),
                CombatStats {
                    attack_power: 50.0,
                    attack_range: 2.0,
                    ..Default::default()
                },
                Health::new(100.0),
            ))
            .id();

        let player = world
            .spawn((Position::new(10.0, 0.0), Health::new(100.0), PlayerTag))
            .id();

        // Add threat so mob targets player
        world
            .get_mut::<ThreatTable>(mob)
            .unwrap()
            .add_threat(player, 100.0, 0.0);

        let mut schedule = Schedule::default();
        schedule.add_systems(mob_ai_system);
        schedule.run(&mut world);

        let ai = world.get::<MobAi>(mob).unwrap();
        assert_eq!(ai.state, AiState::Chase);

        let vel = world.get::<Velocity>(mob).unwrap();
        assert!(vel.vx > 0.0);
        assert_eq!(vel.vy, 0.0);
    }

    #[test]
    fn test_mob_ai_chase_to_attack_and_projectile() {
        let mut world = World::new();
        let clock = SimClock::default();
        world.insert_resource(clock);

        let mob = world
            .spawn((
                Position::new(0.0, 0.0),
                Velocity::new(50.0, 0.0),
                MobAi::new(Position::new(0.0, 0.0), 200.0, 25.0, true), // ranged
                ThreatTable::new(),
                CombatStats {
                    attack_power: 30.0,
                    attack_range: 25.0,
                    attack_cooldown: 1.0,
                    cooldown_timer: 0.0,
                    ..Default::default()
                },
                Health::new(100.0),
            ))
            .id();

        let player = world
            .spawn((Position::new(20.0, 0.0), Health::new(100.0), PlayerTag))
            .id();

        world
            .get_mut::<ThreatTable>(mob)
            .unwrap()
            .add_threat(player, 100.0, 0.0);

        let mut schedule = Schedule::default();
        schedule.add_systems(mob_ai_system);
        schedule.run(&mut world);

        let ai = world.get::<MobAi>(mob).unwrap();
        assert_eq!(ai.state, AiState::Attack);

        let vel = world.get::<Velocity>(mob).unwrap();
        assert_eq!(vel.vx, 0.0);
        assert_eq!(vel.vy, 0.0);

        let stats = world.get::<CombatStats>(mob).unwrap();
        assert_eq!(stats.cooldown_timer, 1.0);

        // Projectile should be spawned
        let mut proj_query = world.query::<&Projectile>();
        let projs: Vec<&Projectile> = proj_query.iter(&world).collect();
        assert_eq!(projs.len(), 1);
        assert_eq!(projs[0].owner, mob);
        assert_eq!(projs[0].target, Some(player));
        assert!(!projs[0].is_player_projectile);
    }

    #[test]
    fn test_mob_ai_leash_return_home() {
        let mut world = World::new();
        let clock = SimClock::default();
        world.insert_resource(clock);

        let mob = world
            .spawn((
                Position::new(250.0, 0.0),
                Velocity::zero(),
                MobAi::new(Position::new(0.0, 0.0), 300.0, 20.0, false).with_leash_distance(200.0),
                ThreatTable::new(),
                CombatStats {
                    attack_power: 40.0,
                    ..Default::default()
                },
                Health::new(100.0),
            ))
            .id();

        let player = world
            .spawn((
                Position::new(260.0, 0.0), // > 200.0 from home (0,0)
                Health::new(100.0),
                PlayerTag,
            ))
            .id();

        world
            .get_mut::<ThreatTable>(mob)
            .unwrap()
            .add_threat(player, 100.0, 0.0);

        let mut schedule = Schedule::default();
        schedule.add_systems(mob_ai_system);
        schedule.run(&mut world);

        let ai = world.get::<MobAi>(mob).unwrap();
        assert_eq!(ai.state, AiState::ReturnHome);

        let threat = world.get::<ThreatTable>(mob).unwrap();
        assert!(threat.is_empty());

        let vel = world.get::<Velocity>(mob).unwrap();
        assert!(vel.vx < 0.0); // Moving back left towards (0, 0)
    }

    #[test]
    fn test_mob_ai_return_home_stops_near_home() {
        let mut world = World::new();
        let clock = SimClock::default();
        world.insert_resource(clock);

        let mut ai = MobAi::new(Position::new(0.0, 0.0), 20.0, 2.0, false);
        ai.state = AiState::ReturnHome;

        let mob = world
            .spawn((
                Position::new(0.6, 0.0), // <= 1.0 from home
                Velocity::new(-20.0, 0.0),
                ai,
                ThreatTable::new(),
                CombatStats::default(),
                Health::new(100.0),
            ))
            .id();

        let mut schedule = Schedule::default();
        schedule.add_systems(mob_ai_system);
        schedule.run(&mut world);

        let ai = world.get::<MobAi>(mob).unwrap();
        assert_eq!(ai.state, AiState::Idle);

        let vel = world.get::<Velocity>(mob).unwrap();
        assert_eq!(vel.vx, 0.0);
        assert_eq!(vel.vy, 0.0);
    }

    #[test]
    fn test_mob_ai_clears_dead_target() {
        let mut world = World::new();
        let clock = SimClock::default();
        world.insert_resource(clock);

        let mob = world
            .spawn((
                Position::new(0.0, 0.0),
                Velocity::zero(),
                MobAi::new(Position::new(0.0, 0.0), 200.0, 20.0, false),
                ThreatTable::new(),
                CombatStats::default(),
                Health::new(100.0),
            ))
            .id();

        let mut dead_health = Health::new(100.0);
        dead_health.take_damage(100.0);
        assert!(!dead_health.is_alive);

        let player = world
            .spawn((Position::new(50.0, 0.0), dead_health, PlayerTag))
            .id();

        world
            .get_mut::<ThreatTable>(mob)
            .unwrap()
            .add_threat(player, 100.0, 0.0);

        let mut schedule = Schedule::default();
        schedule.add_systems(mob_ai_system);
        schedule.run(&mut world);

        let threat = world.get::<ThreatTable>(mob).unwrap();
        assert!(threat.is_empty());

        let ai = world.get::<MobAi>(mob).unwrap();
        assert_ne!(ai.state, AiState::Chase);
    }

    #[test]
    fn only_non_ranged_mob_attacks_are_marked_as_melee_swings() {
        for ranged in [false, true] {
            let mut world = World::new();
            let (mob, target) = (world.spawn_empty().id(), world.spawn_empty().id());
            let ability = if ranged {
                MobAttackAbility::ranged_bolt(0.0, 20.0)
            } else {
                MobAttackAbility::melee_cleave(4.0)
            };
            let mut queue = bevy_ecs::world::CommandQueue::default();
            let mut commands = Commands::new(&mut queue, &world);
            let at = Position::new(0.0, 0.0);
            spawn_mob_attack_projectile(
                &mut commands,
                mob,
                target,
                at,
                1.0,
                0.0,
                ranged,
                4.0,
                10.0,
                Element::Neutral,
                0.5,
            );
            spawn_mob_ability_projectile(
                &mut commands,
                mob,
                target,
                at,
                1.0,
                0.0,
                &ability,
                10.0,
                Element::Neutral,
                0.5,
            );
            queue.apply(&mut world);
            let marked = world
                .query_filtered::<(), With<MeleeSwing>>()
                .iter(&world)
                .count();
            assert_eq!(marked, if ranged { 0 } else { 2 });
        }
    }
}
