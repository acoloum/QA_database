export interface PaginatedResponse<T> {
    data: T[];
    total: number;
    page: number;
    per_page: number;
}

export interface User {
    user_id: string;
    username: string;
    role: string;
    permissions?: Record<string, boolean>;
    display_name?: string | null;
    /** 帳號對應的品管人員（CAPA「我負責的」篩選用；未對應為 null） */
    inspector_id?: number | null;
}

export interface AuthState {
    user: User | null;
    isAuthenticated: boolean;
    isLoading: boolean;
}

export interface LoginResponse {
    token: string;
    username: string;
    user_id: string;
    role: string;
    permissions?: Record<string, boolean>;
    display_name?: string | null;
    inspector_id?: number | null;
    error?: string;
}

export interface VerifyTokenResponse {
    valid: boolean;
    username: string;
    user_id: string;
    role: string;
    permissions?: Record<string, boolean>;
    display_name?: string | null;
    inspector_id?: number | null;
}

export interface UserRecord {
    id: number;
    username: string;
    role: string;
    inspector_id?: number | null;
    is_active: boolean;
    created_at: string | null;
}

