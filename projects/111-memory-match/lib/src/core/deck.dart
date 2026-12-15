import 'dart:math';

/// One picture that appears on exactly two cards. [name] is what a screen
/// reader announces, so the game does not depend on seeing the emoji.
class CardSymbol {
  const CardSymbol(this.emoji, this.name);

  final String emoji;
  final String name;

  @override
  String toString() => name;
}

/// A named set of symbols. Every theme must cover the largest board.
enum CardTheme {
  animals('Animals', [
    CardSymbol('🐶', 'dog'),
    CardSymbol('🐱', 'cat'),
    CardSymbol('🦊', 'fox'),
    CardSymbol('🐼', 'panda'),
    CardSymbol('🐸', 'frog'),
    CardSymbol('🐵', 'monkey'),
    CardSymbol('🦁', 'lion'),
    CardSymbol('🐷', 'pig'),
    CardSymbol('🐰', 'rabbit'),
    CardSymbol('🐨', 'koala'),
    CardSymbol('🦉', 'owl'),
    CardSymbol('🐧', 'penguin'),
    CardSymbol('🐢', 'turtle'),
    CardSymbol('🐙', 'octopus'),
    CardSymbol('🦋', 'butterfly'),
    CardSymbol('🐝', 'bee'),
    CardSymbol('🐳', 'whale'),
    CardSymbol('🦄', 'unicorn'),
  ]),
  food('Food', [
    CardSymbol('🍎', 'apple'),
    CardSymbol('🍌', 'banana'),
    CardSymbol('🍇', 'grapes'),
    CardSymbol('🍓', 'strawberry'),
    CardSymbol('🍉', 'watermelon'),
    CardSymbol('🍍', 'pineapple'),
    CardSymbol('🥑', 'avocado'),
    CardSymbol('🥕', 'carrot'),
    CardSymbol('🌽', 'corn'),
    CardSymbol('🍕', 'pizza'),
    CardSymbol('🍔', 'burger'),
    CardSymbol('🌮', 'taco'),
    CardSymbol('🍣', 'sushi'),
    CardSymbol('🍩', 'doughnut'),
    CardSymbol('🍪', 'cookie'),
    CardSymbol('🧁', 'cupcake'),
    CardSymbol('🍦', 'ice cream'),
    CardSymbol('🧀', 'cheese'),
  ]),
  travel('Travel', [
    CardSymbol('🚗', 'car'),
    CardSymbol('🚲', 'bicycle'),
    CardSymbol('🚂', 'train'),
    CardSymbol('🚀', 'rocket'),
    CardSymbol('🚁', 'helicopter'),
    CardSymbol('🛶', 'canoe'),
    CardSymbol('🎈', 'balloon'),
    CardSymbol('🏰', 'castle'),
    CardSymbol('🗽', 'statue'),
    CardSymbol('🌋', 'volcano'),
    CardSymbol('🌴', 'palm tree'),
    CardSymbol('🌈', 'rainbow'),
    CardSymbol('🌙', 'moon'),
    CardSymbol('🧭', 'compass'),
    CardSymbol('📷', 'camera'),
    CardSymbol('🎒', 'backpack'),
    CardSymbol('🎡', 'ferris wheel'),
    CardSymbol('⚓', 'anchor'),
  ]);

  const CardTheme(this.label, this.symbols);

  final String label;
  final List<CardSymbol> symbols;
}

/// Fisher–Yates: walk from the end, swapping each slot with a uniformly chosen
/// slot at or before it. Every one of the n! orders is equally likely, which
/// the tempting "swap with any slot" version does not achieve.
void fisherYates<T>(List<T> items, Random random) {
  for (var i = items.length - 1; i > 0; i--) {
    final j = random.nextInt(i + 1);
    final tmp = items[i];
    items[i] = items[j];
    items[j] = tmp;
  }
}

/// Deals [pairs] random symbols from [theme], each twice, in random order.
/// The same [random] seed always gives the same board.
List<CardSymbol> dealDeck({
  required int pairs,
  required Random random,
  CardTheme theme = CardTheme.animals,
}) {
  if (pairs < 1 || pairs > theme.symbols.length) {
    throw ArgumentError.value(pairs, 'pairs', 'must be in 1..${theme.symbols.length}');
  }
  final pool = [...theme.symbols];
  fisherYates(pool, random); // which symbols take part
  final chosen = pool.take(pairs);
  final deck = [...chosen, ...chosen];
  fisherYates(deck, random); // where they go
  return deck;
}
