import 'package:flutter/material.dart';

import '../core/game.dart';
import '../core/grid_layout.dart';
import 'flip_card.dart';

/// Lays the cards out in the grid shape that makes them largest.
class Board extends StatelessWidget {
  const Board({super.key, required this.game, required this.onTap});

  static const _gap = 8.0;
  static const _maxCell = 140.0;

  final MemoryGame game;
  final ValueChanged<int> onTap;

  @override
  Widget build(BuildContext context) => LayoutBuilder(
        builder: (context, constraints) {
          final grid = bestGridLayout(
            cards: game.cardCount,
            width: constraints.maxWidth,
            height: constraints.maxHeight,
            gap: _gap,
          );
          // Floor so that rounding can never overflow the available space.
          final cell = grid.cell.clamp(0.0, _maxCell).floorToDouble();
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                for (var row = 0; row < grid.rows; row++)
                  Padding(
                    padding: EdgeInsets.only(top: row == 0 ? 0 : _gap),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (var i = row * grid.columns;
                            i < (row + 1) * grid.columns && i < game.cardCount;
                            i++)
                          Padding(
                            padding: EdgeInsets.only(left: i % grid.columns == 0 ? 0 : _gap),
                            child: FlipCard(
                              key: ValueKey('card-$i'),
                              position: i + 1,
                              size: cell,
                              symbol: game.symbolAt(i),
                              face: game.faceAt(i),
                              onTap: () => onTap(i),
                            ),
                          ),
                      ],
                    ),
                  ),
              ],
            ),
          );
        },
      );
}
