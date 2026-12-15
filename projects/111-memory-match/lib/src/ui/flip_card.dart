import 'dart:math';

import 'package:flutter/material.dart';

import '../core/deck.dart';
import '../core/game.dart';

/// A card that turns around its vertical axis when [face] changes.
class FlipCard extends StatelessWidget {
  const FlipCard({
    super.key,
    required this.position,
    required this.size,
    required this.symbol,
    required this.face,
    required this.onTap,
  });

  final int position; // 1-based, for screen readers
  final double size;
  final CardSymbol symbol;
  final CardFace face;
  final VoidCallback onTap;

  String get _label => switch (face) {
        CardFace.down => 'Card $position, face down',
        CardFace.up => 'Card $position, ${symbol.name}',
        CardFace.matched => 'Card $position, ${symbol.name}, matched',
      };

  @override
  Widget build(BuildContext context) {
    final radius = BorderRadius.circular(size * 0.14);
    final isDown = face == CardFace.down;
    final reduceMotion = MediaQuery.disableAnimationsOf(context);
    return Semantics(
      container: true,
      button: isDown,
      label: _label,
      onTap: isDown ? onTap : null,
      excludeSemantics: true, // replaces the emoji's own description
      child: SizedBox.square(
        dimension: size,
        child: Stack(
          fit: StackFit.expand,
          children: [
            TweenAnimationBuilder<double>(
              tween: Tween<double>(end: isDown ? 0 : 1),
              duration: reduceMotion ? Duration.zero : const Duration(milliseconds: 280),
              curve: Curves.easeInOut,
              builder: (context, turn, _) => _buildTurned(context, turn, radius),
            ),
            // On top of the artwork so ripples and the focus ring stay visible.
            Material(
              type: MaterialType.transparency,
              child: InkWell(borderRadius: radius, onTap: isDown ? onTap : null),
            ),
          ],
        ),
      ),
    );
  }

  /// [turn] runs from 0 (back showing) to 1 (picture showing). Past the half
  /// way point, where the card is edge-on, the picture replaces the back. It
  /// starts half a turn behind so that it does not appear mirrored.
  Widget _buildTurned(BuildContext context, double turn, BorderRadius radius) {
    final showFront = turn > 0.5;
    final angle = showFront ? (turn - 1) * pi : turn * pi;
    return Transform(
      alignment: Alignment.center,
      transform: Matrix4.identity()
        ..setEntry(3, 2, 0.0015) // perspective
        ..rotateY(angle),
      child: showFront ? _buildFront(context, radius) : _buildBack(context, radius),
    );
  }

  Widget _buildBack(BuildContext context, BorderRadius radius) {
    final colors = Theme.of(context).colorScheme;
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: radius,
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [colors.primary, colors.tertiary],
        ),
      ),
      child: Icon(Icons.question_mark, size: size * 0.4, color: colors.onPrimary),
    );
  }

  Widget _buildFront(BuildContext context, BorderRadius radius) {
    final colors = Theme.of(context).colorScheme;
    final matched = face == CardFace.matched;
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: radius,
        color: matched ? colors.primaryContainer : colors.surface,
        border: Border.all(
          color: matched ? colors.primary : colors.outline,
          width: matched ? 3 : 1,
        ),
      ),
      child: Center(
        child: Text(
          symbol.emoji,
          // Sized from the card, so the system text scale must not apply.
          textScaler: TextScaler.noScaling,
          style: TextStyle(fontSize: size * 0.5),
        ),
      ),
    );
  }
}
