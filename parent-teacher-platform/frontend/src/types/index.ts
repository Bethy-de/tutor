export type Role = "PARENT" | "TEACHER" | "ADMIN";
export interface Me { id: number; role: Role; full_name: string; phone: string | null; telegram_linked: boolean; has_password: boolean; has_teacher_profile: boolean }
export interface Config { bot_username: string; platform_name: string; support_phone: string }
export interface Hood { id: number; name: string; is_active?: boolean }
export interface SubCity { id: number; name: string; is_active?: boolean; neighborhoods: Hood[] }
export interface Job {
  id: number; code: string; status: string; open: boolean; sub_city: string; neighborhood: string;
  children: number; days_per_week: number; hours_per_day: number; hourly_rate: number;
  monthly_payment: number; commission_amount: number; teacher_amount: number; published_at: string | null;
}
export interface Contact { name: string; phone: string; latitude: number; longitude: number; maps_url: string }
export interface ParentRequest extends Job {
  request_id: number; request_status: string; created_at: string; contact: Contact; rejection_reason?: string | null;
  teacher?: { name: string; phone: string; qualification: string; subjects: string } | null;
  applications?: AdminApplication[]; teacher_name?: string | null; applications_count?: number;
}
export interface Teacher {
  id: number; full_name: string; phone: string; gender: string | null; age: number; qualification: string;
  institution: string; field_of_study: string; experience: string; subjects: string; residential_area: string;
  has_photo: boolean; has_cv: boolean; telegram_linked: boolean;
}
export interface Payment { id: number; status: string; expected_amount: number; rejection_reason: string | null; created_at: string; reviewed_at: string | null }
export interface Application {
  id: number; status: string; job: Job; commission_amount: number; info_request: string | null;
  info_response: string | null; rejection_reason: string | null; created_at: string; payments: Payment[];
  bank: { bank_name: string; holder_name: string; account_number: string; instructions: string } | null;
  parent_contact: Contact | null;
}
export interface AdminApplication extends Omit<Application, "bank" | "parent_contact"> { teacher: Teacher; cover_note: string | null }
export interface AdminPayment extends Payment {
  application_id: number; job_code: string; teacher_name: string; teacher_phone: string; hourly_rate: number;
  hours_per_day: number; days_per_week: number; weeks: number; commission_percent: number;
  monthly_payment: number; transaction_ref: string | null; reviewed_by: string | null;
}
export interface Paged<T> { items: T[]; total: number; page: number; page_size: number }
