//! The finished pieces of the package: chessmen, draughtsmen, dice, chips, a lamp, a table, a stool, walls. They stand in
//! for what a game has no model of. One file for each look; `tools/table/make_kit.py` of the studio makes them.
//!
//! A piece in the file is only a shape; what it is made of says the name of its surface: "side" takes the wood or the lacquer
//! of whoever owns it, "felt", "brass" and the others are the same for all.
use crate::{Host, Look, Style};
use bevy::gltf::{Gltf, GltfMesh};
use bevy::image::{ImageLoaderSettings, ImageSampler, ImageSamplerDescriptor, ImageAddressMode};
use bevy::math::Affine2;
use bevy::platform::collections::HashMap;
use bevy::light::NotShadowCaster;
use bevy::prelude::*;

/// Where the files of the package are, below `assets/`.
pub(crate) const FILES: &str = "systems/table/";

#[derive(Resource)]
pub(crate) struct Kit {
    pub real: bool,
    /// The panes of the window show a bright sky.
    pub day: bool,
    file: Handle<Gltf>,
    parts: HashMap<String, Vec<(Handle<Mesh>, String)>>,
    surfaces: HashMap<String, Handle<StandardMaterial>>,
    pub ready: bool,
    /// What is written on tiles, by its words.
    signs: HashMap<String, Handle<Mesh>>,
}

/// Which look the game has.
pub(crate) fn is_real(look: &Look, host: &Host) -> bool {
    match look.style {
        Style::Auto => host.real,
        style => style == Style::Realistic,
    }
}

pub(crate) fn open(mut commands: Commands, server: Res<AssetServer>, look: Res<Look>, host: Res<Host>) {
    let real = is_real(&look, &host);
    let file = server.load(format!("{FILES}kit/{}.glb", if real { "real" } else { "simple" }));
    commands.insert_resource(Kit { real, day: false, file, parts: HashMap::default(), surfaces: HashMap::default(), ready: false, signs: HashMap::default() });
}

/// The file is there: what is in it, by name.
pub(crate) fn unpack(kit: Option<ResMut<Kit>>, files: Res<Assets<Gltf>>, meshes: Res<Assets<GltfMesh>>, server: Res<AssetServer>) {
    let Some(mut kit) = kit.filter(|kit| !kit.ready) else { return };
    if server.load_state(&kit.file).is_failed() {
        kit.ready = true; // The table can be played without them, and the log says what is missing.
        return;
    }
    let Some(file) = files.get(&kit.file) else { return };
    let mut parts = HashMap::default();
    for (name, handle) in &file.named_meshes {
        let Some(mesh) = meshes.get(handle) else { return };
        // The name of a part is that of its surface.
        let pieces = mesh.primitives.iter().map(|one| {
            let surface = one.material.as_ref().and_then(|wanted| file.named_materials.iter().find(|(_, other)| *other == wanted)).map_or("side", |one| &*one.0);
            (one.mesh.clone(), surface.to_string())
        });
        parts.insert(name.to_string(), pieces.collect());
    }
    (kit.parts, kit.ready) = (parts, true);
}

impl Kit {
    pub fn has(&self, name: &str) -> bool {
        self.parts.contains_key(name)
    }
    /// Puts a piece there. `side`: the name of whoever owns it.
    pub fn put(&mut self, commands: &mut Commands, craft: &mut Craft, name: &str, side: &str, at: Transform) -> Option<Entity> {
        let parts = self.parts.get(name)?.clone();
        let whole = commands.spawn((at, Visibility::default())).id();
        for (mesh, surface) in parts {
            let surface = self.surface(craft, if surface == "side" { side } else { &surface });
            let part = commands.spawn((Mesh3d(mesh), MeshMaterial3d(surface), Transform::default(), ChildOf(whole))).id();
            // The shade hangs over the middle of the table: what falls in from outside would draw a dark spot beside the cards.
            if name == "lamp" {
                commands.entity(part).insert(NotShadowCaster);
            }
        }
        Some(whole)
    }
    /// What stands on a tile, dark on a pale side and pale on a dark one.
    pub fn sign(&mut self, commands: &mut Commands, craft: &mut Craft, words: &str, side: &str, half: f32, tall: f32) -> Entity {
        let mesh = self.signs.entry(words.to_string()).or_insert_with(|| craft.meshes.add(crate::shapes::signs(words, half * 2.0).mesh())).clone();
        let pale = colour(side).is_some_and(|tint| tint.to_srgba().to_vec3().dot(Vec3::new(0.3, 0.59, 0.11)) < 0.42);
        let ink = if pale { "pale ink" } else { "ink" };
        let surface = self.surfaces.entry(ink.to_string()).or_insert_with(|| craft.materials.add(StandardMaterial {
            base_color: if pale { Color::srgb(0.97, 0.94, 0.86) } else { Color::srgb(0.07, 0.06, 0.08) }, base_color_texture: Some(craft.server.load(format!("{FILES}kit/signs.png"))),
            alpha_mode: AlphaMode::Blend, perceptual_roughness: 0.6, reflectance: 0.3, depth_bias: 4.0, ..default()
        })).clone();
        commands.spawn((Mesh3d(mesh), MeshMaterial3d(surface), Transform::from_translation(Vec3::Y * (tall + 0.0002)), NotShadowCaster)).id()
    }
    /// What something is made of, by a plain word: "light", "dark", "frame", "felt", or the name of a side.
    pub fn surface(&mut self, craft: &mut Craft, name: &str) -> Handle<StandardMaterial> {
        let name = if name == "sky" && self.day { "bright sky" } else { name };
        if let Some(known) = self.surfaces.get(name) {
            return known.clone();
        }
        let made = if self.real { real(name, craft) } else { simple(name) };
        let handle = craft.materials.add(made);
        self.surfaces.insert(name.to_string(), handle.clone());
        handle
    }
}

/// What one needs to make something.
#[derive(bevy::ecs::system::SystemParam)]
pub(crate) struct Craft<'w> {
    pub server: Res<'w, AssetServer>,
    pub meshes: ResMut<'w, Assets<Mesh>>,
    pub materials: ResMut<'w, Assets<StandardMaterial>>,
    pub images: ResMut<'w, Assets<Image>>,
}

impl Craft<'_> {
    /// A picture that repeats, for a surface. `plain`: numbers and not colours.
    pub fn grain(&self, name: &str, plain: bool) -> Handle<Image> {
        self.server.load_builder().with_settings(move |settings: &mut ImageLoaderSettings| {
            settings.is_srgb = !plain;
            settings.sampler = ImageSampler::Descriptor(ImageSamplerDescriptor {
                address_mode_u: ImageAddressMode::Repeat, address_mode_v: ImageAddressMode::Repeat, anisotropy_clamp: 8, ..ImageSamplerDescriptor::linear()
            });
        }).load(format!("{FILES}wood/{name}.jpg"))
    }
}

/// The colour a side is called after.
pub(crate) fn colour(name: &str) -> Option<Color> {
    let name = name.to_lowercase();
    let list = [
        ("white", 0.93, 0.88, 0.78), ("ivory", 0.93, 0.88, 0.78), ("light", 0.86, 0.68, 0.45), ("black", 0.13, 0.11, 0.12), ("dark", 0.33, 0.18, 0.11),
        ("red", 0.72, 0.12, 0.10), ("blue", 0.10, 0.27, 0.62), ("green", 0.12, 0.45, 0.22), ("yellow", 0.93, 0.66, 0.12), ("gold", 0.90, 0.62, 0.18),
        ("orange", 0.90, 0.40, 0.08), ("purple", 0.40, 0.16, 0.52), ("violet", 0.40, 0.16, 0.52), ("pink", 0.88, 0.40, 0.55), ("brown", 0.40, 0.22, 0.12),
        ("grey", 0.45, 0.46, 0.48), ("gray", 0.45, 0.46, 0.48), ("silver", 0.70, 0.72, 0.75), ("cyan", 0.12, 0.60, 0.68), ("teal", 0.08, 0.45, 0.45),
        ("sun", 0.93, 0.66, 0.12), ("moon", 0.45, 0.50, 0.72), ("fire", 0.80, 0.22, 0.06), ("water", 0.10, 0.36, 0.66), ("hunter", 0.12, 0.45, 0.22),
    ];
    list.iter().find(|one| name.contains(one.0)).map(|one| Color::srgb(one.1, one.2, one.3))
}

fn wood(craft: &Craft, name: &str, tint: Color, rough: f32) -> StandardMaterial {
    StandardMaterial {
        base_color: tint, base_color_texture: Some(craft.grain(name, false)), normal_map_texture: Some(craft.grain(&format!("{name}-bumps"), true)),
        perceptual_roughness: rough, reflectance: 0.45, ..default()
    }
}

fn plain(tint: Color, rough: f32) -> StandardMaterial {
    StandardMaterial { base_color: tint, perceptual_roughness: rough, reflectance: 0.4, ..default() }
}

fn real(name: &str, craft: &Craft) -> StandardMaterial {
    let grey = |bright: f32| Color::srgb(bright, bright, bright);
    match name {
        "light" => wood(craft, "light", Color::srgb(1.0, 0.94, 0.84), 0.40),
        "dark" => wood(craft, "dark", grey(0.95), 0.36),
        "frame" | "table" => wood(craft, "frame", grey(0.92), 0.38),
        "line" => plain(Color::srgb(0.80, 0.66, 0.42), 0.45),
        // A piece is polished more than a board. No clear coat: in a dark room it mirrors the blue of the night, and black turns violet.
        "white" | "ivory" => wood(craft, "light", Color::srgb(1.0, 0.97, 0.86), 0.34),
        "black" => wood(craft, "dark", Color::srgb(0.60, 0.56, 0.55), 0.32),
        "felt" => StandardMaterial { reflectance: 0.15, ..wood(craft, "felt", Color::srgb(0.10, 0.36, 0.20), 0.95) },
        "base" => plain(Color::srgb(0.05, 0.16, 0.09), 0.98),
        "bone" => StandardMaterial { clearcoat: 0.5, clearcoat_perceptual_roughness: 0.15, ..plain(Color::srgb(0.93, 0.90, 0.83), 0.35) },
        "pip" => plain(Color::srgb(0.03, 0.03, 0.035), 0.5),
        "brass" => StandardMaterial { metallic: 1.0, ..plain(Color::srgb(0.80, 0.58, 0.28), 0.32) },
        "enamel" => StandardMaterial { clearcoat: 0.6, clearcoat_perceptual_roughness: 0.2, ..plain(Color::srgb(0.05, 0.20, 0.15), 0.35) },
        "shade" => StandardMaterial { emissive: LinearRgba::rgb(0.75, 0.46, 0.18), ..plain(Color::srgb(0.95, 0.86, 0.68), 0.7) },
        "bulb" => StandardMaterial { emissive: LinearRgba::rgb(9.0, 6.0, 2.6), ..plain(Color::WHITE, 0.6) },
        "paper" => StandardMaterial { reflectance: 0.2, ..wood(craft, "wall", grey(0.80), 0.92) },
        "panel" => wood(craft, "frame", grey(0.72), 0.48),
        "floor" => wood(craft, "floor", grey(0.80), 0.55),
        "plaster" => plain(Color::srgb(0.70, 0.66, 0.60), 0.95),
        "cord" => plain(Color::srgb(0.03, 0.03, 0.03), 0.9),
        "sky" => StandardMaterial { emissive: LinearRgba::rgb(0.02, 0.04, 0.10), ..plain(Color::srgb(0.02, 0.03, 0.08), 0.9) },
        "bright sky" => StandardMaterial { emissive: LinearRgba::rgb(1.5, 2.1, 3.0), ..plain(Color::srgb(0.60, 0.76, 0.92), 0.9) },
        "mark" => plain(Color::srgb(0.94, 0.92, 0.86), 0.6),
        other => {
            let tint = colour(other).unwrap_or(Color::srgb(0.55, 0.40, 0.28));
            StandardMaterial { clearcoat: 0.6, clearcoat_perceptual_roughness: 0.18, uv_transform: Affine2::IDENTITY, ..wood(craft, "light", tint, 0.42) }
        }
    }
}

fn simple(name: &str) -> StandardMaterial {
    let colour_of = |red: f32, green: f32, blue: f32| Color::srgb(red, green, blue);
    let made = |tint: Color| StandardMaterial { reflectance: 0.22, ..plain(tint, 0.78) };
    match name {
        "light" => made(colour_of(0.93, 0.78, 0.55)),
        "dark" => made(colour_of(0.50, 0.29, 0.19)),
        "frame" | "table" => made(colour_of(0.42, 0.24, 0.15)),
        "line" => made(colour_of(0.95, 0.80, 0.50)),
        "felt" => made(colour_of(0.16, 0.46, 0.36)),
        "base" => made(colour_of(0.10, 0.24, 0.20)),
        "bone" => made(colour_of(0.97, 0.95, 0.90)),
        "pip" => made(colour_of(0.12, 0.12, 0.16)),
        "brass" => StandardMaterial { reflectance: 0.6, ..plain(colour_of(0.95, 0.70, 0.28), 0.4) },
        "enamel" => made(colour_of(0.16, 0.42, 0.40)),
        "shade" => StandardMaterial { emissive: LinearRgba::rgb(0.8, 0.5, 0.2), ..made(colour_of(0.98, 0.88, 0.66)) },
        "bulb" => StandardMaterial { emissive: LinearRgba::rgb(5.0, 3.4, 1.4), ..made(Color::WHITE) },
        "paper" => made(colour_of(0.40, 0.52, 0.56)),
        "panel" => made(colour_of(0.36, 0.24, 0.20)),
        "floor" => made(colour_of(0.46, 0.31, 0.22)),
        "plaster" => made(colour_of(0.62, 0.58, 0.54)),
        "cord" => made(colour_of(0.08, 0.08, 0.10)),
        "sky" => StandardMaterial { emissive: LinearRgba::rgb(0.03, 0.07, 0.20), ..made(colour_of(0.05, 0.08, 0.22)) },
        "bright sky" => StandardMaterial { emissive: LinearRgba::rgb(0.55, 0.95, 1.35), ..made(colour_of(0.55, 0.80, 0.98)) },
        "mark" => made(colour_of(0.98, 0.96, 0.90)),
        other => made(colour(other).map_or(colour_of(0.70, 0.48, 0.32), |tint| tint.mix(&Color::WHITE, 0.06))),
    }
}
