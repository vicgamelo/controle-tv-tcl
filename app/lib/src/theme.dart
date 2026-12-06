import 'package:flutter/material.dart';

class C {
  static const bg = Color(0xFF0B0D12);
  static const surface = Color(0xFF141821);
  static const raised = Color(0xFF1D2230);
  static const raisedHi = Color(0xFF2A3144);
  static const line = Color(0xFF262C3A);
  static const text = Color(0xFFEEF1F6);
  static const muted = Color(0xFF8E97A8);
  static const accent = Color(0xFF6D8DFF);
  static const danger = Color(0xFFFF6B6B);
  static const ok = Color(0xFF42D392);
}

ThemeData buildTheme() {
  final base = ThemeData(
    useMaterial3: true,
    brightness: Brightness.dark,
    scaffoldBackgroundColor: C.bg,
    colorScheme: const ColorScheme.dark(
      primary: C.accent,
      surface: C.surface,
      onSurface: C.text,
      error: C.danger,
    ),
  );
  return base.copyWith(
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: C.bg,
      hintStyle: const TextStyle(color: Color(0xFF5D6678)),
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: const BorderSide(color: C.line)),
      enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: const BorderSide(color: C.line)),
      focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: const BorderSide(color: C.accent, width: 2)),
    ),
    snackBarTheme: const SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: Color(0xFF2A1C20),
      contentTextStyle: TextStyle(color: Color(0xFFFFD9D9)),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: C.accent,
        foregroundColor: Colors.white,
        minimumSize: const Size(46, 48),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        textStyle: const TextStyle(fontWeight: FontWeight.w600, fontSize: 15),
      ),
    ),
  );
}

const sectionTitle = TextStyle(fontSize: 12, fontWeight: FontWeight.w600, letterSpacing: 1, color: C.muted);
