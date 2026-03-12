# pulse_app/constants/auth_codes.py
"""
Auth response codes.
Synchronised with auth_messages.json
"""


class AuthCodes:

    class Success:
        LOGIN_COMPLETED_SUCCESSFULLY        = "AUTH-020"
        PASSWORD_RESET_SUCCESSFULLY         = "AUTH-022"
        RESET_LINK_SENT_SUCCESSFULLY        = "AUTH-023"
        TOKEN_REFRESHED_SUCCESSFULLY        = "AUTH-025"
        LOGOUT_COMPLETED_SUCCESSFULLY       = "AUTH-026"
        ACTIVATION_VERIFIED_SUCCESSFULLY    = "AUTH-030"
        PASSWORD_SET_SUCCESSFULLY           = "AUTH-033"
        INVITATION_SENT_SUCCESSFULLY        = "AUTH-043"
        OTP_SENT_SUCCESSFULLY               = "AUTH-051" 
        OTP_VERIFIED_SUCCESSFULLY           = "AUTH-052"
        OTP_RESENT_SUCCESSFULLY             = "AUTH-055"  
    class NotFound:
        USER_NOT_FOUND                      = "AUTH-006"

    class Validation:
        INVALID_CREDENTIALS                 = "AUTH-001"
        ACCOUNT_LOCKED                      = "AUTH-002"
        ACCOUNT_DISABLED                    = "AUTH-003"
        NO_ROLE_ASSIGNED                    = "AUTH-004"
        INVALID_INPUT                       = "AUTH-005"
        INVALID_RESET_TOKEN                 = "AUTH-012"
        TOKEN_ALREADY_USED                  = "AUTH-013"
        TOKEN_EXPIRED                       = "AUTH-014"
        EMAIL_SEND_FAILED                   = "AUTH-015"
        AUTHENTICATION_REQUIRED             = "AUTH-016"
        INVALID_TOKEN                       = "AUTH-017"
        INVALID_ACTIVATION_LINK             = "AUTH-031"
        ACCOUNT_ALREADY_ACTIVATED           = "AUTH-032"
        PASSWORD_ALREADY_SET                = "AUTH-041"
        INVALID_USER_STATE                  = "AUTH-042"
        PASSWORD_TOO_SHORT                  = "AUTH-050"
        LOGIN_FAILED                        = "AUTH-024"
        INVALID_OTP                         = "AUTH-053"
        OTP_EXPIRED                         = "AUTH-054"  
    class Warning:
        SAME_PASSWORD_AS_CURRENT            = "AUTH-009"
        TOKEN_EXPIRED_WARNING               = "AUTH-018"