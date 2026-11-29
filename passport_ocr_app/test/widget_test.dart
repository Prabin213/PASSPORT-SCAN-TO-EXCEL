// This is a basic Flutter widget test.
//
// To perform an interaction with a widget in your test, use the WidgetTester
// utility in the flutter_test package. For example, you can send tap and scroll
// gestures. You can also use WidgetTester to find child widgets in your widget
// tree, read text, and verify that the values of widget properties are correct.

import 'package:flutter_test/flutter_test.dart';

import 'package:passport_ocr_app/main.dart';

void main() {
  testWidgets('Passport OCR app smoke test', (WidgetTester tester) async {
    // Build our app and trigger a frame.
    await tester.pumpWidget(const PassportOcrApp());

    // Verify that the dashboard screen title appears.
    expect(find.text('Passport OCR Scanner'), findsOneWidget);
  });
}
