//! Is chance fair? Thousands of shuffles, dice and guesses, counted. The limits are so wide that an honest one stays below
//! them, and every test uses fixed seeds, so it comes out the same each time.
use table_core::*;

/// How far counts are from all being equal: near the number of places for an honest one (chi square, minus its mean, in
/// parts of its usual spread).
fn unfair(counts: &[usize], free: f64) -> f64 {
    let mean = counts.iter().sum::<usize>() as f64 / counts.len() as f64;
    let sum: f64 = counts.iter().map(|count| (*count as f64 - mean).powi(2) / mean).sum();
    (sum - free) / (2.0 * free).sqrt()
}

#[test]
fn every_card_comes_to_every_place_equally_often() {
    let mut counts = vec![0; 52 * 52];
    let mut follows = vec![0; 52 * 52];
    for seed in 0..40_000 {
        let mut things = Things::default();
        things.add_cards(Card::deck(), Spot::Pile(0));
        things.shuffle(Spot::Pile(0), &mut Luck::new(seed));
        let cards: Vec<usize> = things.cards(Spot::Pile(0)).iter().map(|card| card.suit as usize * 13 + card.rank as usize - 1).collect();
        cards.iter().enumerate().for_each(|(place, card)| counts[place * 52 + card] += 1);
        cards.windows(2).for_each(|two| follows[two[0] * 52 + two[1]] += 1);
    }
    assert!(unfair(&counts, 51.0 * 51.0).abs() < 4.0, "a card has a favourite place: {}", unfair(&counts, 51.0 * 51.0));
    // And no card likes to follow another one, as it does after a bad shuffle.
    let pairs: Vec<usize> = (0..52 * 52).filter(|n| n / 52 != n % 52).map(|n| follows[n]).collect();
    assert!(unfair(&pairs, 52.0 * 51.0 - 1.0).abs() < 4.0, "cards stay together: {}", unfair(&pairs, 52.0 * 51.0 - 1.0));
}

#[test]
fn every_order_is_equally_likely() {
    let mut counts = [0; 24];
    let mut luck = Luck::new(3);
    for _ in 0..240_000 {
        let mut four = [0, 1, 2, 3];
        luck.shuffle(&mut four);
        // The number of this order among the 24.
        let order = (0..4).fold(0, |sum, n| sum * (4 - n) + four[n + 1..].iter().filter(|other| **other < four[n]).count());
        counts[order] += 1;
    }
    assert!(unfair(&counts, 23.0).abs() < 4.0, "{counts:?}");
}

#[test]
fn dice_and_seeds() {
    let mut things = Things::default();
    let die = things.add(What::Die(1), Spot::Pile(1));
    let (mut luck, mut counts, mut pairs, mut last) = (Luck::new(11), [0; 6], [0; 36], 0);
    for _ in 0..360_000 {
        let shows = things.roll(die, &mut luck) as usize - 1;
        counts[shows] += 1;
        pairs[last * 6 + shows] += 1;
        last = shows;
    }
    assert!(unfair(&counts, 5.0).abs() < 4.0 && unfair(&pairs, 35.0).abs() < 4.0, "{counts:?} {pairs:?}");
    // One round after the other uses seeds that lie side by side: the first die of each must still be fair.
    let mut first = [0; 6];
    (0..60_000).for_each(|seed| first[Luck::new(seed).die(6) as usize - 1] += 1);
    assert!(unfair(&first, 5.0).abs() < 4.0, "{first:?}");
    let part = (0..100_000).filter(|_| luck.chance(0.3)).count();
    assert!((29_000..31_000).contains(&part) && !luck.chance(0.0) && luck.chance(1.0));
}

#[test]
fn a_guess_is_fair_and_knows_nothing() {
    // Seat 0 holds four cards; eight lie hidden elsewhere. Each of these must be guessed everywhere equally often, and what
    // comes out must be the very same when the hidden cards really lie in another way.
    let mut things = Things::default();
    things.add_cards(Card::deck().into_iter().take(12), Spot::Pile(0));
    things.shuffle(Spot::Pile(0), &mut Luck::new(5));
    things.deal_hands(Spot::Pile(0), 2, 0, 4);
    let mut otherwise = things.clone();
    otherwise.guess(0, &mut Luck::new(77));
    assert!(otherwise.cards(Spot::Hand(1)) != things.cards(Spot::Hand(1)));
    let mine = things.cards(Spot::Hand(0));
    let theirs: Vec<Id> = things.ids().filter(|id| !things.sees(0, *id)).collect();
    let mut hidden: Vec<Card> = theirs.iter().map(|id| things.card(*id)).collect();
    hidden.sort();
    let mut counts = vec![0; 64];
    for seed in 0..32_000 {
        let (mut one, mut other) = (things.clone(), otherwise.clone());
        one.guess(0, &mut Luck::new(seed));
        other.guess(0, &mut Luck::new(seed));
        assert!(one == other, "the guess depends on how the hidden cards really lie");
        assert_eq!(one.cards(Spot::Hand(0)), mine);
        for (place, id) in theirs.iter().enumerate() {
            counts[place * 8 + hidden.iter().position(|card| *card == one.card(*id)).unwrap()] += 1;
        }
    }
    assert!(unfair(&counts, 49.0).abs() < 4.0, "{counts:?}");
}

#[test]
fn a_guess_keeps_what_everybody_can_tell() {
    // Two decks do not mix, hidden dice are rolled anew, and of a hidden piece one sees the side.
    let mut luck = Luck::new(1);
    let mut things = Things::default();
    for (pile, suit) in [(0, Card::OWN), (3, Card::OWN + 1)] {
        for rank in 0..5 {
            let id = things.add(What::Card(Card::new(suit, rank)), Spot::Pile(pile));
            things.close(id);
        }
        things.shuffle(Spot::Pile(pile), &mut luck);
    }
    let die = things.add(What::Die(6), Spot::Hand(1));
    things.show(die, Seen::Owner);
    for side in 0..2 {
        for kind in 0..3 {
            let id = things.add_piece(kind, side, Spot::Field(side as usize * 3 + kind as usize));
            things.close(id);
        }
    }
    // A closed card everybody has seen before is still known; so forget what was open for a moment.
    things.ids().for_each(|id| things.clone().forget(0, id));
    let mut shows = [0; 6];
    for _ in 0..3_000 {
        let mut one = things.clone();
        one.ids().for_each(|id| one.forget(0, id));
        one.guess(0, &mut luck);
        assert!(one.cards(Spot::Pile(0)).iter().all(|card| card.suit == Card::OWN) && one.cards(Spot::Pile(3)).iter().all(|card| card.suit == Card::OWN + 1));
        assert!((0..6).all(|field| one.piece(field).is_some_and(|piece| piece.side as usize == field / 3)));
        shows[one.die(die) as usize - 1] += 1;
    }
    assert!(unfair(&shows, 5.0).abs() < 4.0, "{shows:?}");
}

#[test]
fn cards_that_were_seen_and_shuffled_are_told_from_those_in_a_hand() {
    // The open pile is turned over and mixed: everybody knows which cards are in it, so none of them is guessed into a hand.
    let mut luck = Luck::new(2);
    let mut things = Things::default();
    things.add_cards(Card::deck().into_iter().take(20), Spot::Pile(0));
    things.shuffle(Spot::Pile(0), &mut luck);
    things.deal_hands(Spot::Pile(0), 2, 0, 5);
    things.deal(Spot::Pile(0), Spot::Pile(1), 10);
    things.gather(Spot::Pile(1), Spot::Pile(0));
    things.shuffle(Spot::Pile(0), &mut luck);
    let mut hand = things.cards(Spot::Hand(1));
    hand.sort();
    things.guess(0, &mut luck);
    let mut guessed = things.cards(Spot::Hand(1));
    guessed.sort();
    assert_eq!(hand, guessed);
    // But when the other one mixes his hidden cards into it, nobody can tell any more.
    let mut both = things.clone();
    both.gather(Spot::Hand(1), Spot::Pile(0));
    both.shuffle(Spot::Pile(0), &mut luck);
    both.deal(Spot::Pile(0), Spot::Hand(1), 5);
    let before = both.cards(Spot::Hand(1));
    assert!((0..20).any(|_| { both.guess(0, &mut luck); both.cards(Spot::Hand(1)).iter().any(|card| !before.contains(card)) }));
}
