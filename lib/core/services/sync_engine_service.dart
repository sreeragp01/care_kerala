import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'api_service.dart';
import 'local_database_service.dart';

class SyncEngineService {
  static bool _isSyncing = false;
  static DateTime? _lastSyncedAt;

  static DateTime? get lastSyncedAt => _lastSyncedAt;
  static bool get isSyncing => _isSyncing;

  static Future<int> getPendingCount() async {
    return await LocalDatabaseService.getPendingSyncCount();
  }

  /// Sync 2.0: Pushes queued mutations with unique operation IDs and conflict resolution handling.
  static Future<Map<String, dynamic>> syncPendingQueueV2() async {
    if (_isSyncing) {
      return {'status': 'in_progress', 'synced': 0};
    }
    _isSyncing = true;

    try {
      final pendingItems = await LocalDatabaseService.getPendingSyncQueue();
      if (pendingItems.isEmpty) {
        _isSyncing = false;
        return {'status': 'up_to_date', 'synced': 0};
      }

      debugPrint('SyncEngine 2.0: Pushing ${pendingItems.length} queued operations to Django REST API...');

      final operationsPayload = pendingItems.map((item) {
        final localId = item['local_id'].toString();
        final rawPayload = item['payload_json'] as String? ?? '{}';
        Map<String, dynamic> data = {};
        try {
          data = jsonDecode(rawPayload) as Map<String, dynamic>;
        } catch (_) {}

        return {
          'operation_id': 'op_${localId}_${DateTime.now().millisecondsSinceEpoch}',
          'entity_type': item['operation']?.toString().contains('VITAL') == true ? 'VITALS' : 'VISIT',
          'operation_type': item['operation'] ?? 'CREATE',
          'client_timestamp': DateTime.now().toIso8601String(),
          'payload': data,
        };
      }).toList();

      final body = jsonEncode({
        'device_id': 'flutter_carelink_field_unit',
        'operations': operationsPayload,
      });

      final response = await http.post(
        Uri.parse('${ApiService.baseUrl}/sync/v2/push/'),
        headers: {
          'Content-Type': 'application/json',
          if (ApiService.authToken != null) 'Authorization': 'Bearer ${ApiService.authToken}',
          if (ApiService.activeTenantId != null) 'X-Tenant-ID': ApiService.activeTenantId!,
        },
        body: body,
      );

      if (response.statusCode == 200) {
        final resData = jsonDecode(response.body) as Map<String, dynamic>;
        for (final item in pendingItems) {
          final localId = item['local_id'];
          if (localId != null) {
            await LocalDatabaseService.markQueueItemSynced(localId.toString());
          }
        }
        _lastSyncedAt = DateTime.now();
        _isSyncing = false;
        return {
          'status': 'success',
          'applied': resData['applied'] ?? 0,
          'duplicates': resData['duplicates'] ?? 0,
          'conflicts_resolved': resData['conflicts_resolved'] ?? 0,
        };
      }
    } catch (e) {
      debugPrint('SyncEngine 2.0: Error during push: $e');
    }

    _isSyncing = false;
    return {'status': 'failed', 'synced': 0};
  }

  /// Sync 2.0: Pulls latest delta updates from the server.
  static Future<Map<String, dynamic>?> pullDeltaSync({DateTime? since}) async {
    try {
      final queryParam = since != null ? '?since=${since.toIso8601String()}' : '';
      final response = await http.get(
        Uri.parse('${ApiService.baseUrl}/sync/v2/pull/$queryParam'),
        headers: {
          'Content-Type': 'application/json',
          if (ApiService.authToken != null) 'Authorization': 'Bearer ${ApiService.authToken}',
          if (ApiService.activeTenantId != null) 'X-Tenant-ID': ApiService.activeTenantId!,
        },
      );

      if (response.statusCode == 200) {
        return jsonDecode(response.body) as Map<String, dynamic>;
      }
    } catch (e) {
      debugPrint('SyncEngine 2.0: Error pulling delta sync: $e');
    }
    return null;
  }
}
