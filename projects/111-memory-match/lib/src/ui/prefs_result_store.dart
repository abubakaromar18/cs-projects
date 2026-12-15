import 'package:shared_preferences/shared_preferences.dart';

import '../core/best_results.dart';

/// Keeps best results in the platform's key-value store.
class PrefsResultStore implements ResultStore {
  static const _key = 'best_results_v1';

  @override
  Future<String?> read() async => (await SharedPreferences.getInstance()).getString(_key);

  @override
  Future<void> write(String data) async {
    await (await SharedPreferences.getInstance()).setString(_key, data);
  }
}
