import re
import time
import streamlit as st
from src.db import supabase

def password_strength(pw: str) -> tuple[str, list[str]]:
    checks = {
        "length": len(pw) >= 10,
        "upper": bool(re.search(r"[A-Z]", pw)),
        "lower": bool(re.search(r"[a-z]", pw)),
        "digit": bool(re.search(r"\d", pw)),
        "symbol": bool(re.search(r"[^\w\s]", pw)),
    }
    passed = sum(checks.values())
    missing_keys = [k for k, v in checks.items() if not v]
    
    display_names = {
        "length": "At least 10 characters",
        "upper": "At least one uppercase letter (A-Z)",
        "lower": "At least one lowercase letter (a-z)",
        "digit": "At least one number (0-9)",
        "symbol": "At least one special character (e.g., !@#$%)",
    }
    missing = [display_names[k] for k in missing_keys]
    
    if passed <= 2:
        return "weak", missing
    if passed in (3, 4):
        return "medium", missing
    return "strong", missing

def handle_oauth_callback():
    js_redirect = f"""
    <script>
    if (window.parent.location.hash) {{
        const hash = window.parent.location.hash.substring(1);
        const params = new URLSearchParams(hash);
        if (params.has('access_token')) {{
            const token = params.get('access_token');
            const refresh = params.get('refresh_token') || '';
            const parentDoc = window.parent.document;
            const script = parentDoc.createElement('script');
            script.textContent = `
                document.cookie = "sb_access_token=" + ${{JSON.stringify(token)}} + "; path=/; max-age=2592000; SameSite=Lax";
                document.cookie = "sb_refresh_token=" + ${{JSON.stringify(refresh)}} + "; path=/; max-age=2592000; SameSite=Lax";
                window.location.href = window.location.origin + window.location.pathname + "?restore_access_token=" + ${{JSON.stringify(token)}} + "&restore_refresh_token=" + ${{JSON.stringify(refresh)}};
            `;
            parentDoc.head.appendChild(script);
        }}
    }}
    </script>
    """
    st.components.v1.html(js_redirect, height=0, width=0)

def render_auth_ui():
    handle_oauth_callback()

    if "auth_mode" not in st.session_state:
        st.session_state["auth_mode"] = "login"
    if "otp_email" not in st.session_state:
        st.session_state["otp_email"] = None

    with st.container(border=True, key="login_card"):
        st.markdown(
            """
            <div style="text-align: center; margin-bottom: 24px;">
                <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="margin-bottom: 8px;">
                    <path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z" />
                </svg>
                <div style="font-family: 'Fraunces', serif; font-size: 24px; font-weight: 700; color: var(--text-primary);">
                    SpecForge AI
                </div>
                <div style="font-size: 13px; color: var(--text-secondary); margin-top: 4px;">
                    Requirements & SRS Generation System
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

        if st.session_state["otp_email"]:
            st.subheader("Verify Your Email")
            st.write(f"Please enter the 6-digit confirmation code sent to **{st.session_state['otp_email']}**.")
            
            otp_code = st.text_input("6-Digit Code", max_chars=6, key="otp_code_input")
            
            col1, col2 = st.columns(2)
            with col1:
                if st.button("Verify Code", use_container_width=True):
                    if not otp_code:
                        st.error("Please enter the verification code.")
                    else:
                        try:
                            result = supabase.auth.verify_otp({
                                "email": st.session_state["otp_email"],
                                "token": otp_code,
                                "type": "signup"
                            })
                            if result.session:
                                st.session_state["session"] = result.session
                                st.session_state["user_id"] = result.session.user.id
                                st.session_state["otp_email"] = None
                                
                                profile = supabase.table("profiles").select("*").eq("id", result.session.user.id).execute()
                                if profile.data:
                                    st.session_state["theme"] = profile.data[0].get("theme_preference", "light")
                                else:
                                    st.session_state["theme"] = "light"
                                
                                st.rerun()
                            else:
                                st.error("Verification failed. Check the code or try again.")
                        except Exception as e:
                            st.error(f"Error: {str(e)}")
            
            with col2:
                if "otp_sent_at" not in st.session_state:
                    st.session_state["otp_sent_at"] = time.time() - 60
                
                cooldown = 45
                elapsed = time.time() - st.session_state["otp_sent_at"]
                
                if elapsed < cooldown:
                    st.button(f"Resend code ({int(cooldown - elapsed)}s)", disabled=True, use_container_width=True)
                else:
                    if st.button("Resend code", use_container_width=True):
                        try:
                            supabase.auth.resend({"type": "signup", "email": st.session_state["otp_email"]})
                            st.session_state["otp_sent_at"] = time.time()
                            st.info("Verification code resent.")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Failed to resend code: {str(e)}")
            
            if st.button("Back to Login/Signup", use_container_width=True):
                st.session_state["otp_email"] = None
                st.rerun()
                
            return

        tab_login, tab_signup = st.tabs(["Sign In", "Sign Up"])

        with tab_login:
            email = st.text_input("Email Address", key="login_email")
            password = st.text_input("Password", type="password", key="login_password")
            
            if st.button("Sign In with Email", use_container_width=True):
                if not email or not password:
                    st.error("Please provide both email and password.")
                else:
                    try:
                        res = supabase.auth.sign_in_with_password({"email": email, "password": password})
                        if res.session:
                            if not res.session.user.email_confirmed_at:
                                st.session_state["otp_email"] = email
                                st.info("Email is unverified. Directing to verification screen.")
                                st.rerun()
                            else:
                                st.session_state["session"] = res.session
                                st.session_state["user_id"] = res.session.user.id
                                
                                profile = supabase.table("profiles").select("*").eq("id", res.session.user.id).execute()
                                if profile.data:
                                    st.session_state["theme"] = profile.data[0].get("theme_preference", "light")
                                else:
                                    st.session_state["theme"] = "light"
                                    
                                st.rerun()
                        else:
                            st.error("Sign-in failed.")
                    except Exception as e:
                        st.error(f"Sign-in error: {str(e)}")

        with tab_signup:
            signup_email = st.text_input("Email Address", key="signup_email")
            signup_password = st.text_input("Password", type="password", key="signup_password")
            
            strength = "weak"
            missing_reqs = []
            if signup_password:
                strength, missing_reqs = password_strength(signup_password)
            
            st.markdown("**Password Strength:**")
            if signup_password:
                bar_color = "#E63946" if strength == "weak" else ("#FFB703" if strength == "medium" else "#2D6A4F")
                progress_val = 20 if strength == "weak" else (60 if strength == "medium" else 100)
                
                st.markdown(
                    f"""
                    <div style="height: 6px; width: 100%; background-color: var(--border, #E3E0DA); border-radius: 3px; overflow: hidden; margin-bottom: 8px;">
                        <div style="height: 100%; width: {progress_val}%; background-color: {bar_color}; border-radius: 3px; transition: width 0.3s ease;"></div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
                if missing_reqs:
                    st.markdown("<p style='font-size: 0.85em; color: var(--text-secondary, #5C6660); margin-bottom: 12px;'>Missing criteria:</p>", unsafe_allow_html=True)
                    for req in missing_reqs:
                        st.markdown(f"<p style='font-size: 0.85em; color: var(--text-secondary, #5C6660); margin: 0 0 4px 8px;'>• {req}</p>", unsafe_allow_html=True)
                else:
                    st.markdown("<p style='font-size: 0.85em; color: #2D6A4F; font-weight: bold;'>Strong password meets all requirements!</p>", unsafe_allow_html=True)
            else:
                st.markdown(
                    """
                    <div style="height: 6px; width: 100%; background-color: var(--border, #E3E0DA); border-radius: 3px; overflow: hidden; margin-bottom: 8px;"></div>
                    """,
                    unsafe_allow_html=True
                )
                
            signup_disabled = (strength != "strong" or not signup_email)
            
            if st.button("Create Account", disabled=signup_disabled, use_container_width=True):
                server_strength, _ = password_strength(signup_password)
                if server_strength != "strong":
                    st.error("Password does not meet strong complexity criteria.")
                else:
                    try:
                        res = supabase.auth.sign_up({
                            "email": signup_email,
                            "password": signup_password,
                            "options": {"data": {"theme_preference": "light"}}
                        })
                        st.session_state["otp_email"] = signup_email
                        st.session_state["otp_sent_at"] = time.time()
                        st.info("Verification code sent to your email. Please enter it below.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Sign-up error: {str(e)}")

        st.markdown("<hr style='margin: 16px 0; border: 0; border-top: 1px solid var(--border);'/>", unsafe_allow_html=True)
        try:
            host = st.context.headers.get("host", "localhost:8501")
            proto = st.context.headers.get("x-forwarded-proto", "http")
            redirect_to = f"{proto}://{host}"
            res = supabase.auth.sign_in_with_oauth({
                "provider": "google",
                "options": {"redirect_to": redirect_to}
            })
            if res.url:
                st.markdown(f"""
                <a href="{res.url}" target="_blank" style="
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    gap: 12px;
                    width: 100%;
                    padding: 10px 16px;
                    background-color: var(--surface);
                    color: var(--text-primary);
                    border: 1px solid var(--border);
                    border-radius: 6px;
                    text-decoration: none;
                    font-family: 'Inter', sans-serif;
                    font-weight: 600;
                    font-size: 14px;
                    transition: all 0.2s ease;
                    box-sizing: border-box;
                " onmouseover="this.style.borderColor='var(--accent)'; this.style.backgroundColor='var(--accent-soft)';" onmouseout="this.style.borderColor='var(--border)'; this.style.backgroundColor='var(--surface)';">
                    <svg width="18" height="18" viewBox="0 0 18 18" style="display: block;">
                        <path fill="#4285F4" d="M17.64 9.2c0-.63-.06-1.25-.16-1.84H9v3.47h4.84a4.14 4.14 0 0 1-1.8 2.71v2.26h2.91a8.78 8.78 0 0 0 2.69-6.6Z"/>
                        <path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.2l-2.91-2.26a5.52 5.52 0 0 1-8.51-2.9H.47v2.33A9 9 0 0 0 9 18Z"/>
                        <path fill="#FBBC05" d="M3.54 10.64a5.4 5.4 0 0 1 0-3.28V5.03H.47a9 9 0 0 0 0 7.94l3.07-2.33Z"/>
                        <path fill="#EA4335" d="M9 3.58c1.32 0 2.5.45 3.44 1.35L15 2.1A9 9 0 0 0 .47 5.03l3.07 2.33A5.48 5.48 0 0 1 9 3.58Z"/>
                    </svg>
                    Continue with Google
                </a>
                """, unsafe_allow_html=True)
        except Exception as e:
            st.error(f"Google sign-in error: {str(e)}")
