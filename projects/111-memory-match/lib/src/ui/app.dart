import 'package:flutter/material.dart';

import 'game_controller.dart';
import 'game_page.dart';

class MemoryMatchApp extends StatefulWidget {
  const MemoryMatchApp({super.key, required this.createController});

  /// Called once. The app owns the controller and disposes it.
  final GameController Function() createController;

  @override
  State<MemoryMatchApp> createState() => _MemoryMatchAppState();
}

class _MemoryMatchAppState extends State<MemoryMatchApp> {
  late final GameController _controller = widget.createController();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  ThemeData _theme(Brightness brightness) => ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.teal, brightness: brightness),
      );

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'Memory Match',
        debugShowCheckedModeBanner: false,
        theme: _theme(Brightness.light),
        darkTheme: _theme(Brightness.dark),
        home: GamePage(controller: _controller),
      );
}
