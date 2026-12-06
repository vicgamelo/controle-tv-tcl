import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'theme.dart';

/// Botão que dispara ao encostar; com [repeat], segurar repete (setas, volume, canal).
class PressButton extends StatefulWidget {
  const PressButton({
    super.key,
    required this.onPress,
    required this.child,
    this.repeat = false,
    this.color = C.raised,
    this.pressedColor = C.raisedHi,
    this.radius = 18,
    this.shape = BoxShape.rectangle,
    this.semantics,
    this.height,
  });

  final VoidCallback onPress;
  final Widget child;
  final bool repeat;
  final Color color;
  final Color pressedColor;
  final double radius;
  final BoxShape shape;
  final String? semantics;
  final double? height;

  @override
  State<PressButton> createState() => _PressButtonState();
}

class _PressButtonState extends State<PressButton> {
  bool _down = false;
  Timer? _hold;
  Timer? _repeat;

  void _start() {
    HapticFeedback.lightImpact();
    setState(() => _down = true);
    widget.onPress();
    if (widget.repeat) {
      _hold = Timer(const Duration(milliseconds: 450), () {
        _repeat = Timer.periodic(const Duration(milliseconds: 140), (_) => widget.onPress());
      });
    }
  }

  void _stop() {
    _hold?.cancel();
    _repeat?.cancel();
    if (mounted) setState(() => _down = false);
  }

  @override
  void dispose() {
    _hold?.cancel();
    _repeat?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: widget.semantics,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTapDown: (_) => _start(),
        onTapUp: (_) => _stop(),
        onTapCancel: _stop,
        child: AnimatedScale(
          scale: _down ? 0.95 : 1,
          duration: const Duration(milliseconds: 80),
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 80),
            height: widget.height,
            decoration: BoxDecoration(
              color: _down ? widget.pressedColor : widget.color,
              shape: widget.shape,
              borderRadius: widget.shape == BoxShape.rectangle ? BorderRadius.circular(widget.radius) : null,
            ),
            alignment: Alignment.center,
            child: widget.child,
          ),
        ),
      ),
    );
  }
}

/// Botão com ícone e legenda (Voltar, Início, Menu…).
class KeyButton extends StatelessWidget {
  const KeyButton({super.key, required this.icon, this.label, required this.onPress, this.repeat = false, this.height = 58, this.active = false});

  final IconData icon;
  final String? label;
  final VoidCallback onPress;
  final bool repeat;
  final double height;
  final bool active;

  @override
  Widget build(BuildContext context) {
    final color = active ? C.accent : C.text;
    return PressButton(
      onPress: onPress,
      repeat: repeat,
      height: height,
      semantics: label,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 22, color: color),
          if (label != null) ...[
            const SizedBox(height: 3),
            Text(label!, style: TextStyle(fontSize: 11.5, color: active ? C.accent : C.muted)),
          ],
        ],
      ),
    );
  }
}

class Panel extends StatelessWidget {
  const Panel({super.key, required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: C.surface,
          borderRadius: BorderRadius.circular(22),
          border: Border.all(color: C.line),
        ),
        child: child,
      );
}

void toast(BuildContext context, String text) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(text), duration: const Duration(seconds: 4)));
}
