/**
 * API client communicating with Magikolist backend.
 * Automatically injects client-side tokens from IndexedDB for zero-knowledge operation.
 */

import { getLocalItem } from './storage';

async function apiRequest(endpoint, method = 'GET', body = null) {
  const oauthToken = await getLocalItem('oauth_token');
  const geminiKey = await getLocalItem('gemini_api_key');

  const headers = { 'Content-Type': 'application/json' };

  let requestBody = body ? { ...body } : null;
  if (requestBody && typeof requestBody === 'object' && !Array.isArray(requestBody)) {
    if (oauthToken && !requestBody.oauth_token) {
      requestBody.oauth_token = oauthToken;
    }
    if (geminiKey && !requestBody.gemini_api_key) {
      requestBody.gemini_api_key = geminiKey;
    }
  }

  const response = await fetch(endpoint, {
    method,
    headers,
    body: requestBody ? JSON.stringify(requestBody) : null,
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(errorData.detail || `HTTP Error ${response.status}`);
  }

  return response.json();
}

export const api = {
  // Auth
  startDeviceCode: () => apiRequest('/api/auth/device/code', 'POST'),
  pollDeviceToken: (device_code) => apiRequest('/api/auth/device/poll', 'POST', { device_code }),
  getProfile: (user_id = 'default') => apiRequest(`/api/auth/profile/${user_id}`),
  saveProfile: (payload) => apiRequest('/api/auth/profile', 'POST', payload),

  // Playlists
  syncPlaylist: async (playlist_id) => {
    const cloudEnabled = Boolean(await getLocalItem('cloud_automation_enabled'));
    return apiRequest('/api/playlists/sync', 'POST', {
      playlist_id,
      persist_to_server: cloudEnabled,
    });
  },
  listPlaylists: () => apiRequest('/api/playlists'),
  listAccountPlaylists: (limit = 50) => apiRequest('/api/playlists/library', 'POST', { limit }),
  extractByContributor: (playlist_id, contributor, tracks, new_title = null, privacy = 'PRIVATE') =>
    apiRequest('/api/playlists/extract-contributor', 'POST', {
      playlist_id,
      contributor,
      tracks,
      ...(new_title?.trim() ? { new_title: new_title.trim() } : {}),
      privacy,
    }),
  getPlaylist: (playlist_id) => apiRequest(`/api/playlists/${playlist_id}`),

  // Shuffle
  executeShuffle: async (
    playlist_id,
    mode = 'in_place',
    tracks = null,
    playlist_title = null,
    mirror_title = null,
    max_moves = null,
    seen_video_ids = null
  ) => {
    const cloudEnabled = Boolean(await getLocalItem('cloud_automation_enabled'));
    return apiRequest('/api/shuffle', 'POST', {
      playlist_id,
      mode,
      persist_to_server: cloudEnabled,
      ...(mirror_title?.trim() ? { mirror_title: mirror_title.trim() } : {}),
      ...(max_moves ? { max_moves } : {}),
      ...(seen_video_ids && seen_video_ids.length ? { seen_video_ids } : {}),
      ...(tracks ? { tracks, playlist_title } : {}),
    });
  },
  listSnapshots: (playlist_id) => apiRequest(`/api/shuffle/snapshots/${playlist_id}`),
  getShuffleProgress: (playlist_id) => apiRequest(`/api/shuffle/progress/${playlist_id}`),
  rollback: (snapshot_id) => apiRequest('/api/shuffle/rollback', 'POST', { snapshot_id }),

  // Car Blocks
  generateBlocks: (playlist_id, block_size = 150, tracks = null, playlist_title = null) =>
    apiRequest('/api/blocks/partition', 'POST', {
      playlist_id,
      block_size,
      ...(tracks ? { tracks, playlist_title } : {}),
    }),
  publishBlock: (block) => apiRequest('/api/blocks/publish', 'POST', { block }),
  refreshRotation: async (
    playlist_id,
    rotation_size = 150,
    tracks = null,
    playlist_title = null,
    seen_video_ids = null
  ) => {
    const cloudEnabled = Boolean(await getLocalItem('cloud_automation_enabled'));
    return apiRequest('/api/blocks/rotation', 'POST', {
      playlist_id,
      rotation_size,
      persist_to_server: cloudEnabled,
      ...(tracks ? { tracks, playlist_title } : {}),
      ...(seen_video_ids ? { seen_video_ids } : {}),
    });
  },

  // AI Curation
  curate: (playlist_id, prompt, target_count = 50, tracks = null) =>
    apiRequest('/api/curate', 'POST', {
      playlist_id,
      prompt,
      target_count,
      ...(tracks ? { tracks } : {}),
    }),
};
