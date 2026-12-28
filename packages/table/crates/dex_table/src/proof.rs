//! DEX tries the rules with the finished program, without a window: `DEX_TABLE_PROOF=1000 game.exe` writes one line and ends.
use table_core::{prove, Game, Proof, Start};

/// Does nothing unless DEX has asked. The line is `DEX_TABLE_PROOF {json}`, see `Report::json`; the program ends with 0 when
/// the rules hold and with 1 when they do not.
pub fn prove_if_asked<G: Game>(start: impl FnOnce() -> Start) {
    let Some(rounds) = std::env::var("DEX_TABLE_PROOF").ok().and_then(|rounds| rounds.parse().ok()) else { return };
    let report = prove::<G>(&start(), &Proof { rounds, duels: (rounds / 5).max(100), ..Proof::default() });
    println!("DEX_TABLE_PROOF {}", report.json());
    std::process::exit(!report.fine() as i32);
}
