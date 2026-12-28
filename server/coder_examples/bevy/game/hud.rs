use bevy::prelude::*;
use super::{camera::Lesson, rules::*};

#[derive(Component)]
struct GoalText;

pub fn plugin(app: &mut App) {
    app.add_systems(OnEnter(Phase::Briefing), screen).add_systems(OnEnter(Phase::Playing), show)
        .add_systems(OnEnter(Phase::Won), screen).add_systems(OnEnter(Phase::Lost), screen)
        .add_systems(Update, refresh.run_if(in_state(Phase::Playing)));
}

fn label(text: &str, size: f32) -> impl Bundle {
    (Text::new(text), TextFont::from_font_size(FontSize::Px(size)))
}

fn screen(mut commands: Commands, phase: Res<State<Phase>>) {
    let (title, key) = match phase.get() {
        Phase::Briefing => ("Take the tower", "[Enter]  Start"),
        Phase::Won => ("Tower taken", "[R]  Play again"),
        _ => ("All tanks lost", "[R]  Play again"),
    };
    commands.spawn((DespawnOnExit(*phase.get()), BackgroundColor(Color::BLACK.with_alpha(0.5)),
        Node { width: percent(100), height: percent(100), position_type: PositionType::Absolute,
               flex_direction: FlexDirection::Column, align_items: AlignItems::Center,
               justify_content: JustifyContent::Center, ..default() },
        children![label(title, 56.0), label(key, 26.0)]));
}

fn show(mut commands: Commands) {
    commands.spawn((DespawnOnExit(Phase::Playing), BackgroundColor(Color::BLACK.with_alpha(0.7)),
        Node { position_type: PositionType::Absolute, left: px(18), top: px(18), padding: UiRect::all(px(12)), ..default() },
        children![(GoalText, label("", 22.0))]));
}

fn refresh(units: Units, lesson: Res<Lesson>, mut texts: Query<&mut Text, With<GoalText>>) {
    let enemies = units.iter().filter(|unit| *unit.2 == Side::Enemy).count();
    for mut text in &mut texts {
        text.0 = format!("Take the tower: {enemies} enemies near\n{}", lesson.now()).trim_end().into();
    }
}
