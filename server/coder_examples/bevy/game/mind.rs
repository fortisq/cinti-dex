use bevy::prelude::*;
use crate::{DexAct, DexDice, DexLoud};
use super::{rules::*, units::nearest};

#[derive(Default, Clone, Copy, PartialEq)]
pub enum Mood { #[default] Calm, Alert, Act, Afraid }

/// `wait`: seconds until the next decision.
#[derive(Component, Default)]
pub struct Mind { pub mood: Mood, pub home: Vec3, pub about: Vec3, pub sees: bool, pub wait: f32 }

pub fn plugin(app: &mut App) {
    app.add_systems(Update, think.run_if(in_state(Phase::Playing)));
}

fn think(mut commands: Commands, time: Res<Time>, mut dice: ResMut<DexDice>, mut loud: MessageReader<DexLoud>,
         mut minds: Query<(Entity, &mut Mind, &Transform, &Unit)>, others: Units) {
    // From where, how far, about what: every bang, and friends who call.
    let news: Vec<(Vec3, f32, Vec3)> = loud.read().map(|bang| (bang.at, bang.radius, bang.at))
        .chain(minds.iter().filter(|mind| mind.1.sees).map(|(_, mind, at, _)| (at.translation, 20.0, mind.about))).collect();
    for (who, mut mind, place, unit) in &mut minds {
        let at = place.translation;
        let seen = nearest(at, unit.kind.range * 1.3, Side::Enemy, &others).map(|found| found.1);
        let noticed = seen.or(news.iter().find(|(from, far, _)| from.distance(at) < *far).map(|news| news.2));
        mind.about = noticed.unwrap_or(mind.about);
        mind.sees = seen.is_some();
        mind.wait -= time.delta_secs();
        let mood = match mind.mood {
            Mood::Alert if mind.wait > 0.0 => Mood::Alert,
            _ if mind.mood == Mood::Afraid || mind.sees && unit.health < unit.kind.health * 0.4 => Mood::Afraid,
            Mood::Calm if noticed.is_none() => Mood::Calm,
            Mood::Calm => Mood::Alert,
            Mood::Act if noticed.is_none() && mind.wait <= 0.0 => Mood::Calm,
            _ => Mood::Act,
        };
        if mood == Mood::Afraid && at.length() > 80.0 { commands.entity(who).try_despawn(); } // got away
        if mood == mind.mood && mind.wait > 0.0 { continue; }
        mind.mood = mood;
        // Always a little to the side.
        let away = Quat::from_rotation_y(dice.range(-0.6, 0.6)) * (at - mind.about).with_y(0.0).normalize_or(Vec3::Z);
        let (wait, goal) = match mood {
            Mood::Calm => (dice.range(3.0, 9.0), mind.home + away * dice.range(0.0, 8.0)),
            Mood::Alert => (dice.range(0.4, 1.1), at), // nobody reacts at once
            Mood::Act => (dice.range(4.0, 7.0), mind.about + away * unit.kind.range * 0.7),
            Mood::Afraid => (6.0, at + away * 40.0),
        };
        mind.wait = wait;
        let mut body = commands.entity(who);
        body.try_insert(Goal(goal)).try_remove::<DexAct>();
        if mood == Mood::Alert { body.try_insert(DexAct::Duck); }
    }
}
