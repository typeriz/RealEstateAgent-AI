export type WalkthroughStatus =
  | 'draft'
  | 'uploaded'
  | 'queued'
  | 'processing'
  | 'frames_extracted'
  | 'colmap_running'
  | 'colmap_complete'
  | 'splat_training'
  | 'splat_generated'
  | 'ready'
  | 'failed'
  | 'ffmpeg_missing'
  | 'colmap_missing'
  | 'opensplat_missing'
  | 'processor_not_configured';

export interface WalkthroughProcessorHealth {
  status: string;
  processing_enabled: boolean;
  processor: string;
  local_processor: string;
  ffmpeg_available: boolean;
  colmap_available: boolean;
  opensplat_available: boolean;
  storage_writable: boolean;
  cuda_available: boolean;
  cuda_required: boolean;
  message: string;
}

export interface WalkthroughConfig {
  enabled: boolean;
  processing_enabled: boolean;
  manual_splat_upload_enabled: boolean;
  max_video_size_mb: number;
  frame_interval_seconds: number;
  max_frames: number;
  processor: string;
  local_processor?: string | null;
  local_processor_output_format?: string | null;
  processor_health?: WalkthroughProcessorHealth | null;
}

export interface WalkthroughProcessingJob {
  id: string;
  walkthrough_id: string;
  status: WalkthroughStatus;
  processor_type: string;
  viewer_asset_file_id?: string | null;
  viewer_asset_url?: string | null;
  error_code?: string | null;
  error_message?: string | null;
  progress_percent: number;
  frame_count: number;
  metrics?: Record<string, unknown>;
  quality_estimate?: 'good' | 'fair' | 'poor' | 'unknown';
  quality_warnings?: string[];
  next_recommended_step?: string | null;
  created_at?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface WalkthroughAsset {
  id: string;
  walkthrough_id: string;
  managed_download_id: string;
  asset_type: 'video' | 'frame_set' | 'gaussian_splat' | 'thumbnail' | 'viewer_config';
  filename: string;
  mime_type: string;
  file_url: string;
  public_or_signed_url?: string | null;
  size_bytes: number;
  asset_format?: string | null;
  metadata?: Record<string, unknown>;
  created_at?: string | null;
}

export interface PropertyWalkthrough {
  id: string;
  lead_id?: number | null;
  listing_id?: number | null;
  title: string;
  property_address?: string | null;
  source_video_file_id?: string | null;
  status: WalkthroughStatus;
  processing_job?: WalkthroughProcessingJob | null;
  assets: WalkthroughAsset[];
  share_enabled?: boolean;
  share_expires_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface WalkthroughListResponse {
  items: PropertyWalkthrough[];
}

export interface WalkthroughViewerAsset {
  asset_id: string;
  managed_download_id: string;
  asset_format: string;
  mime_type: string;
  url: string;
  filename: string;
}

export interface WalkthroughViewerResponse {
  status: WalkthroughStatus;
  walkthrough: {
    id: string;
    title: string;
    property_address?: string | null;
    listing_id?: number | null;
    lead_id?: number | null;
    status: WalkthroughStatus;
  };
  viewer_asset?: WalkthroughViewerAsset | null;
  fallback_video_url?: string | null;
  quality?: {
    estimate?: 'good' | 'fair' | 'poor' | 'unknown';
    warnings?: string[];
    next_recommended_step?: string;
    metrics?: Record<string, unknown>;
    viewer_fallback_available?: boolean;
  };
  message?: string | null;
}

export interface WalkthroughMarketingCopyResponse {
  channel: string;
  subject: string;
  body: string;
  walkthrough_id: string;
  listing_id?: number | null;
}

export interface WalkthroughShareResponse {
  token: string;
  public_url: string;
  expires_at: string;
}
