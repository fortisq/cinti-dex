//! The cards: one thin, bent card for each face, all of the same paper and so of one surface. The faces are on one sheet; a
//! picture of the game's own lies in the frame of an empty card.
use crate::kit::{Craft, FILES};
use crate::shapes::{self, CardCut};
use crate::Look;
use bevy::asset::LoadState;
use bevy::mesh::UvChannel;
use bevy::platform::collections::HashMap;
use bevy::prelude::*;
use table_core::{Card, Game};

/// Columns and rows of the sheet.
const SHEET: Vec2 = Vec2::new(14.0, 4.0);
/// In the last column: the joker, the back, an empty card with a frame, the other joker.
const LAST: usize = 13;
const BACK: usize = 1;
const EMPTY: usize = 2;
/// How thick a card is. A real one has 0.3 millimetres; from the seat one sees the edge of this one as well.
pub(crate) const THICK: f32 = 0.0004;

#[derive(Resource)]
pub(crate) struct Deck {
    pub size: Vec2,
    /// The sheet the game wants, and the one of the package with the empty card.
    paper: [Handle<StandardMaterial>; 2],
    cards: HashMap<(usize, usize, usize, bool), Handle<Mesh>>,
    frame: Handle<Mesh>,
    pictures: HashMap<String, (Handle<Image>, Handle<StandardMaterial>)>,
}

/// The frame on an empty card, as parts of its width and height.
const FRAME: Vec2 = Vec2::new(0.80, 0.857);

impl Deck {
    pub fn new(craft: &mut Craft, look: &Look, real: bool) -> Self {
        let own = format!("{FILES}cards/{}.png", if real { "classic" } else { "simple" });
        let sheet = |path: String, craft: &mut Craft| {
            let (picture, weave) = (craft.server.load(path), real.then(|| craft.grain("linen-bumps", true)));
            craft.materials.add(StandardMaterial {
                base_color_texture: Some(picture), perceptual_roughness: if real { 0.48 } else { 0.7 }, reflectance: if real { 0.42 } else { 0.25 },
                normal_map_texture: weave, normal_map_channel: UvChannel::Uv1, ..default()
            })
        };
        let package = sheet(own, craft);
        let wanted = if look.faces.is_empty() { package.clone() } else { sheet(look.faces.to_string(), craft) };
        let cut = cut(look.card, LAST, EMPTY, false);
        // The inside of the frame has the shape of the picture on it.
        let frame = craft.meshes.add(shapes::inlay(look.card * FRAME, &cut));
        Deck { size: look.card, paper: [wanted, package], cards: HashMap::default(), frame, pictures: HashMap::default() }
    }

    /// Dresses a thing as this card. `held`: in a hand it bends more. `hidden`: it has its back on both sides, so that nobody reads it from the side.
    pub fn dress<G: Game>(&mut self, commands: &mut Commands, craft: &mut Craft, entity: Entity, card: Card, held: bool, hidden: bool) {
        let picture = Look::picture::<G>(card).filter(|path| self.there(craft, path) && !hidden);
        let (column, row, sheet) = match (&picture, card) {
            (Some(_), _) => (LAST, EMPTY, 1),
            _ if hidden => (LAST, BACK, if card.suit >= Card::OWN { 1 } else { 0 }),
            // A picture that is missing: a usual card in its place, so that the game can be played all the same.
            _ if card.suit >= Card::OWN => (card.rank as usize % 13, card.rank as usize / 13 % 4, 0),
            _ if card.suit >= 4 => (LAST, if card.rank % 2 == 1 { 3 } else { 0 }, if card.rank % 2 == 1 { 1 } else { 0 }),
            _ => ((card.rank.clamp(1, 13) - 1) as usize, card.suit as usize, 0),
        };
        let size = self.size;
        let mesh = self.cards.entry((column, row, sheet, held)).or_insert_with(|| craft.meshes.add(shapes::card(&cut(size, column, row, held)))).clone();
        commands.entity(entity).insert((Mesh3d(mesh), MeshMaterial3d(self.paper[sheet].clone()))).despawn_related::<Children>();
        if let Some((_, surface)) = picture.and_then(|path| self.pictures.get(&path)) {
            commands.spawn((Mesh3d(self.frame.clone()), MeshMaterial3d(surface.clone()), Transform::default(), ChildOf(entity)));
        }
    }

    /// Whether the picture is one of the game; until one knows, yes.
    fn there(&mut self, craft: &mut Craft, path: &str) -> bool {
        let (image, _) = self.pictures.entry(path.to_string()).or_insert_with(|| {
            let image: Handle<Image> = craft.server.load(path.to_string());
            let surface = StandardMaterial { base_color_texture: Some(image.clone()), perceptual_roughness: 0.6, reflectance: 0.3, depth_bias: 4.0, ..default() };
            (image, craft.materials.add(surface))
        });
        !matches!(craft.server.load_state(&*image), LoadState::Failed(_))
    }

    /// Asks for all pictures of a game early, so that it is known which of them are there.
    pub fn ask<G: Game>(&mut self, craft: &mut Craft) {
        for number in 0..G::PICTURES.len() {
            if let Some(path) = Look::picture::<G>(Card::own(number as u8)) {
                self.there(craft, &path);
            }
        }
    }
}

fn cut(size: Vec2, column: usize, row: usize, held: bool) -> CardCut {
    let cell = |column: usize, row: usize| {
        let from = Vec2::new(column as f32, row as f32);
        // A hair inside, so that no neighbour shines through from afar.
        Rect::from_corners((from + 0.004) / SHEET, (from + 0.996) / SHEET)
    };
    let face = cell(column, row);
    CardCut { size, thick: THICK, bend: if held { 0.0035 } else { 0.0011 }, face, back: cell(LAST, BACK), paper: face.min + face.size() * Vec2::new(0.02, 0.5) }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_card_has_its_own_place_on_the_sheet() {
        let size = Vec2::new(0.07, 0.098);
        let ace = cut(size, 0, 0, false).face;
        let king = cut(size, 12, 3, false).face;
        assert!(ace.min.min_element() > 0.0 && ace.max.x < 1.0 / 14.0 && king.max.y < 1.0 && king.min.y > 0.75);
        assert_eq!(cut(size, 0, 0, false).back, cut(size, 5, 2, true).back);
    }
}
