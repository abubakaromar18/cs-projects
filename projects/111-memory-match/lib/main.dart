import 'dart:math';

import 'package:flutter/material.dart';

import 'memory_core.dart';
import 'src/ui/app.dart';
import 'src/ui/game_controller.dart';
import 'src/ui/prefs_result_store.dart';

void main() {
  runApp(
    MemoryMatchApp(
      createController: () => GameController(
        store: PrefsResultStore(),
        clock: monotonicClock(),
        random: Random(),
      ),
    ),
  );
}
