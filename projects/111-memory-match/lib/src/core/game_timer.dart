/// Reads a monotonic clock: time since some arbitrary fixed origin.
typedef Clock = Duration Function();

/// A [Clock] backed by [Stopwatch]. Unlike `DateTime.now()` it never jumps when
/// the user or the network changes the system time.
Clock monotonicClock() {
  final watch = Stopwatch()..start();
  return () => watch.elapsed;
}

/// A stopwatch that can be paused, with an injectable clock so tests never
/// have to sleep.
///
/// It stores *when* it was started instead of counting ticks, so a delayed or
/// dropped UI tick cannot make it drift.
class GameTimer {
  GameTimer(this._clock);

  final Clock _clock;
  Duration _banked = Duration.zero; // total of all finished running spans
  Duration? _runningSince;

  bool get isRunning => _runningSince != null;

  Duration get elapsed {
    final since = _runningSince;
    return since == null ? _banked : _banked + (_clock() - since);
  }

  void start() => _runningSince ??= _clock();

  void stop() {
    _banked = elapsed;
    _runningSince = null;
  }
}

/// `m:ss`, rounding down, e.g. `1:05`. Minutes keep growing past an hour.
String formatElapsed(Duration d) =>
    '${d.inMinutes}:${(d.inSeconds % 60).toString().padLeft(2, '0')}';
