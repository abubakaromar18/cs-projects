/// Board sizes. [parTime] feeds the time bonus in `scoring.dart`.
enum Difficulty {
  easy('Easy', pairs: 6, parTime: Duration(seconds: 45)),
  medium('Medium', pairs: 10, parTime: Duration(seconds: 90)),
  hard('Hard', pairs: 18, parTime: Duration(seconds: 210));

  const Difficulty(this.label, {required this.pairs, required this.parTime});

  final String label;
  final int pairs;
  final Duration parTime;

  int get cards => pairs * 2;
}
