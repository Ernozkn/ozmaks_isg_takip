"""
ÖZMAKS İSG Yönetim Paneli
Modern, kullanıcı dostu ve kapsamlı personel takip sistemi
Google Sheets veritabanı ile entegre
"""

import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import datetime, timedelta
from streamlit_gsheets import GSheetsConnection
from io import BytesIO
import os
from fpdf import FPDF
import requests
import re

# ============================================================================
# SAYFA YAPILANDIRMASI
# ============================================================================
st.set_page_config(
    page_title="ÖZMAKS İSG Yönetim Paneli",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============================================================================
# GÜVENLİK FONKSİYONU - ŞİFRE KONTROLÜ
# ============================================================================
def check_password():
    """Basit şifre kontrolü ile giriş ekranı"""
    
    def password_entered():
        """Şifre doğrulama callback fonksiyonu"""
        if st.session_state["password"] == st.secrets["password"]:
            st.session_state["password_correct"] = True
            del st.session_state["password"]  # Şifreyi temizle
        else:
            st.session_state["password_correct"] = False
    
    # İlk kez giriliyorsa
    if "password_correct" not in st.session_state:
        st.markdown("## 🔐 ÖZMAKS İSG Paneli Girişi")
        st.text_input(
            "Şifre", 
            type="password", 
            on_change=password_entered, 
            key="password"
        )
        st.info("💡 Lütfen giriş yapmak için şifrenizi girin.")
        return False
    
    # Şifre yanlışsa
    elif not st.session_state["password_correct"]:
        st.markdown("## 🔐 ÖZMAKS İSG Paneli Girişi")
        st.text_input(
            "Şifre", 
            type="password", 
            on_change=password_entered, 
            key="password"
        )
        st.error("⛔ Şifre hatalı! Lütfen tekrar deneyin.")
        return False
    
    # Şifre doğru
    else:
        return True

# ============================================================================
# VERİTABANI BAĞLANTISI
# ============================================================================
@st.cache_resource
def get_connection():
    """Google Sheets bağlantısını oluştur ve cache'le"""
    try:
        conn = st.connection("gsheets", type=GSheetsConnection)
        return conn
    except Exception as e:
        st.error(f"❌ Veritabanı bağlantı hatası: {str(e)}")
        st.stop()

def load_data(ttl=5):
    """Google Sheets'ten personel verisini yükle"""
    try:
        conn = get_connection()
        # ttl=5 yaparak API kotasını koruyoruz (5 saniyelik önbellek)
        df = conn.read(ttl=ttl)
        df = df.dropna(how='all')
        
        # Tarih sütunlarını datetime'a çevir
        date_cols = ['İşe Giriş Tarihi', 'MYK Geçerlilik Tarihi']
        for col in date_cols:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors='coerce')
        
        return df
    except Exception as e:
        # Hata detayını göster (Geliştirme aşamasında faydalı)
        # st.error(f"Veri yükleme hatası: {str(e)}")
        return pd.DataFrame()

def save_data(df):
    """Personel verisini Google Sheets'e kaydet"""
    try:
        conn = get_connection()
        
        # Veri temizliği ve tarih formatlama
        df_save = df.copy()
        
        # Tarih sütununu string formatına çevir
        date_cols = ['İşe Giriş Tarihi', 'MYK Geçerlilik Tarihi']
        for col in date_cols:
            if col in df_save.columns:
                df_save[col] = df_save[col].apply(
                    lambda x: x.strftime('%Y-%m-%d') if pd.notnull(x) and hasattr(x, 'strftime') else str(x) if pd.notnull(x) else ''
                )
            
        # NaN değerleri temizle
        df_save = df_save.fillna("")
        
        # Güncelleme yap
        conn.update(data=df_save)
        
        # Cache'i temizle
        st.cache_resource.clear()
        
        return True
    except Exception as e:
        st.error(f"❌ Veri kaydetme hatası: {str(e)}")
        return False

def load_groups(ttl=5):
    """Grupları/Dosyaları 'Ayarlar' sayfasından yükle"""
    try:
        conn = get_connection()
        df_groups = conn.read(worksheet="Ayarlar", ttl=ttl)
        
        if df_groups.empty or 'Grup_Adi' not in df_groups.columns:
            return ["Genel"]
            
        groups = df_groups['Grup_Adi'].dropna().unique().tolist()
        return sorted(groups) if groups else ["Genel"]
    except Exception as e:
        return ["Genel"]

def save_groups(groups_list):
    """Grupları 'Ayarlar' sayfasına kaydet"""
    try:
        conn = get_connection()
        df = pd.DataFrame({'Grup_Adi': groups_list})
        conn.update(worksheet="Ayarlar", data=df)
        st.cache_resource.clear()
        return True
    except Exception as e:
        st.error(f"❌ Grup kaydetme hatası: {str(e)}")
        return False

def load_accident_data(ttl=5):
    """İş kazaları verisini yükle"""
    try:
        conn = get_connection()
        try:
            df = conn.read(worksheet="Is_Kazalari", ttl=ttl)
        except:
            return pd.DataFrame(columns=['ID', 'Tarih', 'Personel', 'Konu', 'Aciklama'])
        
        df = df.dropna(how='all')
        if 'Tarih' in df.columns:
            df['Tarih'] = pd.to_datetime(df['Tarih'], errors='coerce')
        return df
    except Exception as e:
        return pd.DataFrame(columns=['ID', 'Tarih', 'Personel', 'Konu', 'Aciklama'])

def save_accident_data(df):
    """İş kazaları verisini kaydet"""
    try:
        conn = get_connection()
        
        # Veri temizliği
        df_save = df.copy()
        
        if 'Tarih' in df_save.columns:
            df_save['Tarih'] = df_save['Tarih'].apply(
                lambda x: x.strftime('%Y-%m-%d') if pd.notnull(x) and hasattr(x, 'strftime') else str(x) if pd.notnull(x) else ''
            )
            
        df_save = df_save.fillna("")
        
        conn.update(worksheet="Is_Kazalari", data=df_save)
        st.cache_resource.clear()
        return True
    except Exception as e:
        st.error(f"❌ İş kazası kaydetme hatası: {str(e)}")
        return False

def load_leave_data(ttl=5):
    """İzin verisini yükle"""
    try:
        conn = get_connection()
        try:
            df = conn.read(worksheet="Izin_Takip", ttl=ttl)
        except:
            return pd.DataFrame(columns=['ID', 'Personel', 'Baslangic', 'Bitis', 'Gun_Sayisi', 'Aciklama'])
        
        df = df.dropna(how='all')
        for col in ['Baslangic', 'Bitis']:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors='coerce')
        return df
    except Exception as e:
        return pd.DataFrame(columns=['ID', 'Personel', 'Baslangic', 'Bitis', 'Gun_Sayisi', 'Aciklama'])

def save_leave_data(df):
    """İzin verisini kaydet"""
    try:
        conn = get_connection()
        df_save = df.copy()
        
        for col in ['Baslangic', 'Bitis']:
            if col in df_save.columns:
                df_save[col] = df_save[col].apply(
                    lambda x: x.strftime('%Y-%m-%d') if pd.notnull(x) and hasattr(x, 'strftime') else str(x) if pd.notnull(x) else ''
                )
        
        df_save = df_save.fillna("")
        conn.update(worksheet="Izin_Takip", data=df_save)
        st.cache_resource.clear()
        return True
    except Exception as e:
        st.error(f"❌ İzin kaydetme hatası: {str(e)}")
        return False

# ============================================================================
# YARDIMCI FONKSİYONLAR
# ============================================================================
class PDF(FPDF):
    def header(self):
        self.set_font('Arial', 'B', 15)
        self.cell(0, 10, 'OZMAKS ISG YONETIM SISTEMI', 0, 1, 'C')
        self.ln(5)

    def footer(self):
        self.set_y(-15)
        self.set_font('Arial', 'I', 8)
        self.cell(0, 10, f'Sayfa {self.page_no()}', 0, 0, 'C')

def create_pdf(personel, form_type):
    """PDF Belgesi Oluştur"""
    pdf = PDF()
    pdf.add_page()
    
    tr_map = str.maketrans("ğĞıİşŞçÇöÖüÜ", "gGiIsScCoOuU")
    
    if form_type == "zimmet":
        title = "ZIMMET FORMU"
        body = f"""
        Tarih: {datetime.now().strftime('%d.%m.%Y')}
        
        Asagida bilgileri bulunan personele belirtilen ekipmanlar teslim edilmistir.
        
        PERSONEL BILGILERI
        ------------------
        Ad Soyad: {personel['Ad Soyad']}
        TC No: {personel['TC No']}
        Gorevi: {personel['Görevi']}
        Firma: {personel['Firma']}
        
        TESLIM EDILEN EKIPMANLAR
        ------------------------
        1. Baret
        2. Is Ayakkabisi
        3. Reflektorlu Yelek
        4. Is Eldiveni
        
        Teslim Alan                                Teslim Eden
        (Imza)                                     (Imza)
        """
    elif form_type == "egitim":
        title = "EGITIM KATILIM FORMU"
        body = f"""
        Tarih: {datetime.now().strftime('%d.%m.%Y')}
        
        Asagida bilgileri bulunan personel ISG Temel Egitimine katilmistir.
        
        PERSONEL BILGILERI
        ------------------
        Ad Soyad: {personel['Ad Soyad']}
        TC No: {personel['TC No']}
        Gorevi: {personel['Görevi']}
        Firma: {personel['Firma']}
        
        EGITIM DETAYLARI
        ----------------
        Egitim Konusu: Temel Is Sagligi ve Guvenligi
        Egitim Suresi: 4 Saat
        Egitimci: ISG Uzmani
        
        Katilimci                                  Egitimci
        (Imza)                                     (Imza)
        """
    
    pdf.set_font("Arial", 'B', 16)
    pdf.cell(0, 10, title, 0, 1, 'C')
    pdf.ln(10)
    pdf.set_font("Arial", size=12)
    body = body.translate(tr_map)
    pdf.multi_cell(0, 10, body)
    return pdf.output(dest='S').encode('latin-1')

def send_telegram_message(token, chat_id, message):
    if not token or not chat_id: return False, "Eksik bilgi"
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        response = requests.post(url, json={"chat_id": chat_id, "text": message})
        return (True, "OK") if response.status_code == 200 else (False, response.text)
    except Exception as e:
        return False, str(e)

def validate_tc(tc):
    return tc and len(tc) == 11 and tc.isdigit()

def validate_phone(phone):
    if not phone: return True
    clean = re.sub(r'\D', '', phone)
    return (len(clean) == 10 and clean.startswith('5')) or (len(clean) == 11 and clean.startswith('05'))

def df_to_excel(df):
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False)
    return output.getvalue()

# ============================================================================
# ANA UYGULAMA
# ============================================================================
def main():
    if not check_password():
        return

    # --- BAĞLANTI TESTİ ---
    try:
        conn = get_connection()
        # Basit bir okuma denemesi (Cache süresini artırdık)
        conn.read(ttl=60)
    except Exception as e:
        # Kota hatası ise kullanıcıyı uyar ama durdurma
        if "429" in str(e) or "Quota exceeded" in str(e):
            st.warning("⚠️ Google Sheets API kotası dolu. Lütfen biraz bekleyin.")
        else:
            st.error("🚨 Veritabanı Bağlantı Hatası!")
            st.error(f"Hata Detayı: {str(e)}")
            st.warning("Lütfen .streamlit/secrets.toml dosyasındaki Google Sheets ayarlarını kontrol edin.")
            st.stop()

    # --- SIDEBAR ---
    st.sidebar.title("ÖZMAKS Menü")
    st.sidebar.markdown("---")
    
    # GRUP YÖNETİMİ (SIDEBAR)
    st.sidebar.header("⚙️ Ayarlar (Dosya/Grup)")
    
    # Grup Ekle
    with st.sidebar.expander("➕ Yeni Grup Ekle"):
        with st.form("sidebar_grup_ekle", clear_on_submit=True):
            yeni_grup = st.text_input("Grup Adı")
            if st.form_submit_button("Ekle"):
                if yeni_grup:
                    grps = load_groups()
                    if yeni_grup not in grps:
                        grps.append(yeni_grup)
                        save_groups(grps)
                        st.success(f"'{yeni_grup}' eklendi!")
                        st.rerun()
                    else:
                        st.warning("Bu grup zaten var.")
    
    # Grup Sil
    with st.sidebar.expander("🗑️ Grup Sil"):
        grps = load_groups()
        if grps:
            sil_grup = st.selectbox("Silinecek Grup", grps)
            if st.button("Seçili Grubu Sil"):
                grps.remove(sil_grup)
                save_groups(grps)
                st.success("Grup silindi!")
                st.rerun()
        else:
            st.info("Silinecek grup yok.")

    st.sidebar.markdown("---")
    
    # Telegram Ayarları
    with st.sidebar.expander("🔔 Bildirim Ayarları"):
        telegram_token = st.text_input("Bot Token", type="password", key="tg_token")
        telegram_chat_id = st.text_input("Chat ID", key="tg_chat_id")
        if st.button("Test Mesajı"):
            if telegram_token and telegram_chat_id:
                ok, msg = send_telegram_message(telegram_token, telegram_chat_id, "🔔 ÖZMAKS İSG: Test mesajı")
                if ok: st.success("Gönderildi!")
                else: st.error(msg)

    st.sidebar.markdown("---")
    st.sidebar.caption(f"📅 {datetime.now().strftime('%d.%m.%Y')}")
    st.sidebar.caption("ÖZMAKS İSG v2.0")

    # --- ANA SAYFA ---
    st.title("ÖZMAKS İSG Yönetim Paneli")
    
    tab1, tab2, tab3, tab4 = st.tabs(["👷 Personel Listesi", "⚠️ İş Kazaları", "✈️ İzin Yönetimi", "📂 Raporlar"])

    # ========================================================================
    # TAB 1: PERSONEL YÖNETİMİ
    # ========================================================================
    with tab1:
        sub_t1, sub_t2, sub_t3, sub_t4 = st.tabs(["📋 Liste & Ara", "➕ Personel Ekle", "✏️ Düzenle / Sil", "📄 Belge Oluştur"])
        
        # 1.1 LİSTELEME VE ARAMA
        with sub_t1:
            df = load_data()
            if not df.empty:
                arama = st.text_input("🔍 İsim veya TC ile Ara", placeholder="Ahmet, 12345...")
                
                df_show = df.copy()
                
                # --- İZİN BİLGİSİ ENTEGRASYONU ---
                try:
                    df_izin = load_leave_data()
                    if not df_izin.empty and 'Personel' in df_izin.columns and 'Gun_Sayisi' in df_izin.columns:
                        # İzin tablosundaki "ID - İsim" formatından ID'yi ayıkla
                        df_izin['Personel_ID'] = df_izin['Personel'].apply(
                            lambda x: int(float(str(x).split(' - ')[0])) if ' - ' in str(x) else 0
                        )
                        
                        # Kişi bazlı toplam gün sayısı
                        izin_ozet = df_izin.groupby('Personel_ID')['Gun_Sayisi'].sum().reset_index()
                        izin_ozet.columns = ['ID', 'Toplam İzin (Gün)']
                        
                        # Ana tablo ile birleştir
                        df_show['ID'] = pd.to_numeric(df_show['ID'], errors='coerce').fillna(0).astype(int)
                        df_show = pd.merge(df_show, izin_ozet, on='ID', how='left')
                        df_show['Toplam İzin (Gün)'] = df_show['Toplam İzin (Gün)'].fillna(0).astype(int)
                    else:
                        df_show['Toplam İzin (Gün)'] = 0
                except Exception as e:
                    df_show['Toplam İzin (Gün)'] = 0
                # ---------------------------------

                if arama:
                    df_show = df_show[
                        df_show['Ad Soyad'].str.contains(arama, case=False, na=False) | 
                        df_show['TC No'].astype(str).str.contains(arama, na=False)
                    ]
                
                # Tarih formatı
                if 'İşe Giriş Tarihi' in df_show.columns:
                    df_show['İşe Giriş Tarihi'] = df_show['İşe Giriş Tarihi'].dt.strftime('%Y-%m-%d')
                
                st.dataframe(df_show, use_container_width=True)
                st.caption(f"Toplam {len(df_show)} kayıt listelendi.")
            else:
                st.info("Henüz kayıtlı personel yok.")

        # 1.2 PERSONEL EKLEME
        with sub_t2:
            gruplar = load_groups()
            gorev_listesi = ['Formen', 'Mühendis', 'Isg', 'Usta', 'Operatör', 'Destek personel', 'Myk lı personel', 'Yardımcı personel']
            
            with st.form("personel_ekle"):
                c1, c2 = st.columns(2)
                with c1:
                    ad = st.text_input("Ad Soyad *")
                    tc = st.text_input("TC No *", max_chars=11)
                    tel = st.text_input("Telefon")
                    firma = st.selectbox("Firma / Dosya *", gruplar)
                    myk_belgesi = st.text_input("MYK Belgesi (Varsa)", placeholder="Belge No / Adı")
                with c2:
                    gorev = st.selectbox("Görevi *", gorev_listesi)
                    kan = st.selectbox("Kan Grubu", ["A Rh+", "A Rh-", "B Rh+", "B Rh-", "AB Rh+", "AB Rh-", "0 Rh+", "0 Rh-"])
                    giris = st.date_input("İşe Giriş Tarihi")
                    durum = st.selectbox("Durum", ["Aktif", "Pasif"])
                    myk_tarihi = st.date_input("MYK Geçerlilik Tarihi", value=None)
                
                dosya = st.file_uploader("Evrak Yükle (Opsiyonel)", type=['pdf', 'jpg', 'png'])
                
                if st.form_submit_button("Kaydet", type="primary"):
                    if not ad or not tc or not firma:
                        st.error("Lütfen zorunlu alanları doldurun (*)")
                    elif not validate_tc(tc):
                        st.error("Geçersiz TC No")
                    else:
                        df = load_data()
                        if not df.empty and 'TC No' in df.columns and tc in df['TC No'].astype(str).values:
                            st.error("Bu TC ile kayıt zaten var!")
                        else:
                            # Dosya kaydet
                            yol = ""
                            if dosya:
                                if not os.path.exists("uploads"): os.makedirs("uploads")
                                fname = f"{tc}_{datetime.now().strftime('%Y%m%d')}.{dosya.name.split('.')[-1]}"
                                fpath = os.path.join("uploads", fname)
                                with open(fpath, "wb") as f: f.write(dosya.getbuffer())
                                yol = fpath
                            
                            new_id = 1 if df.empty else df['ID'].max() + 1
                            new_row = pd.DataFrame([{
                                'ID': new_id, 'Ad Soyad': ad, 'TC No': tc, 'Telefon': tel,
                                'Firma': firma, 'Görevi': gorev, 'Kan Grubu': kan,
                                'İşe Giriş Tarihi': giris, 'Durum': durum, 'Dosya Yolu': yol,
                                'MYK Belgesi': myk_belgesi, 'MYK Geçerlilik Tarihi': myk_tarihi
                            }])
                            
                            save_data(pd.concat([df, new_row], ignore_index=True))
                            st.success(f"{ad} eklendi!")

        # 1.3 DÜZENLE / SİL
        with sub_t3:
            df = load_data()
            if not df.empty:
                # ID'yi güvenli bir şekilde string'e çevirip formatla
                secim = st.selectbox(
                    "İşlem Yapılacak Personel", 
                    df.apply(lambda x: f"{int(float(x['ID'])) if pd.notnull(x['ID']) else 0} - {x['Ad Soyad']}", axis=1)
                )
                if secim:
                    # ID'yi güvenli bir şekilde al
                    try:
                        pid = int(float(secim.split(' - ')[0]))
                    except:
                        pid = 0
                        
                    p_rows = df[df['ID'] == pid]
                    if not p_rows.empty:
                        p = p_rows.iloc[0]
                        
                        action = st.radio("İşlem Seçin", ["Düzenle", "Sil"], horizontal=True)
                        
                        if action == "Düzenle":
                            with st.form("duzenle_form"):
                                c1, c2 = st.columns(2)
                                with c1:
                                    n_ad = st.text_input("Ad Soyad", value=p['Ad Soyad'])
                                    n_tc = st.text_input("TC No", value=p['TC No'])
                                    n_tel = st.text_input("Telefon", value=p['Telefon'] if pd.notna(p['Telefon']) else "")
                                    n_firma = st.selectbox("Firma", load_groups(), index=load_groups().index(p['Firma']) if p['Firma'] in load_groups() else 0)
                                    n_myk = st.text_input("MYK Belgesi", value=p['MYK Belgesi'] if 'MYK Belgesi' in p and pd.notna(p['MYK Belgesi']) else "")
                                with c2:
                                    gorev_listesi = ['Formen', 'Mühendis', 'Isg', 'Usta', 'Operatör', 'Destek personel', 'Myk lı personel', 'Yardımcı personel']
                                    n_gorev = st.selectbox("Görevi", gorev_listesi, index=gorev_listesi.index(p['Görevi']) if p['Görevi'] in gorev_listesi else 0)
                                    n_kan = st.selectbox("Kan Grubu", ["A Rh+", "A Rh-", "B Rh+", "B Rh-", "AB Rh+", "AB Rh-", "0 Rh+", "0 Rh-"], index=["A Rh+", "A Rh-", "B Rh+", "B Rh-", "AB Rh+", "AB Rh-", "0 Rh+", "0 Rh-"].index(p['Kan Grubu']) if p['Kan Grubu'] in ["A Rh+", "A Rh-", "B Rh+", "B Rh-", "AB Rh+", "AB Rh-", "0 Rh+", "0 Rh-"] else 0)
                                    n_durum = st.selectbox("Durum", ["Aktif", "Pasif"], index=0 if p['Durum'] == "Aktif" else 1)
                                    
                                    # MYK Tarihi
                                    val_myk_date = None
                                    if 'MYK Geçerlilik Tarihi' in p and pd.notna(p['MYK Geçerlilik Tarihi']):
                                        try:
                                            val_myk_date = pd.to_datetime(p['MYK Geçerlilik Tarihi']).date()
                                        except:
                                            val_myk_date = None
                                    n_myk_tarih = st.date_input("MYK Geçerlilik Tarihi", value=val_myk_date)
                                
                                if st.form_submit_button("Güncelle"):
                                    df.loc[df['ID'] == pid, ['Ad Soyad', 'TC No', 'Telefon', 'Firma', 'Görevi', 'Kan Grubu', 'Durum', 'MYK Belgesi', 'MYK Geçerlilik Tarihi']] = [n_ad, n_tc, n_tel, n_firma, n_gorev, n_kan, n_durum, n_myk, n_myk_tarih]
                                    save_data(df)
                                    st.success("Güncellendi!")
                                    st.rerun()
                        
                        else: # Sil
                            st.error(f"{p['Ad Soyad']} silinecek! Bu işlem geri alınamaz.")
                            if st.button("🗑️ Kesinlikle Sil"):
                                df = df[df['ID'] != pid]
                                save_data(df)
                                st.success("Silindi!")
                                st.rerun()
                    else:
                        st.warning("Seçilen ID ile eşleşen personel bulunamadı.")
            else:
                st.info("Personel yok.")

        # 1.4 BELGE OLUŞTUR
        with sub_t4:
            df = load_data()
            if not df.empty:
                secim_pdf = st.selectbox(
                    "Personel Seç", 
                    df.apply(lambda x: f"{int(float(x['ID'])) if pd.notnull(x['ID']) else 0} - {x['Ad Soyad']}", axis=1), 
                    key="pdf_secim"
                )
                if secim_pdf:
                    try:
                        pid = int(float(secim_pdf.split(' - ')[0]))
                    except:
                        pid = 0
                        
                    p_rows = df[df['ID'] == pid]
                    if not p_rows.empty:
                        p = p_rows.iloc[0]
                        
                        tip = st.radio("Belge Tipi", ["Zimmet Formu", "Eğitim Katılım Formu"])
                        if st.button("PDF İndir"):
                            pdf_bytes = create_pdf(p, "zimmet" if tip == "Zimmet Formu" else "egitim")
                            st.download_button("📥 İndir", pdf_bytes, f"{p['Ad Soyad']}_{tip}.pdf", "application/pdf")

    # ========================================================================
    # TAB 2: İŞ KAZALARI
    # ========================================================================
    with tab2:
        st.subheader("🚑 İş Kazası Kaydı")
        df_p = load_data()
        if df_p.empty:
            st.warning("Personel listesi boş.")
        else:
            with st.form("kaza_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                with c1:
                    k_tarih = st.date_input("Kaza Tarihi")
                    k_personel = st.selectbox(
                        "Personel", 
                        df_p.apply(lambda x: f"{int(float(x['ID'])) if pd.notnull(x['ID']) else 0} - {x['Ad Soyad']}", axis=1)
                    )
                with c2:
                    k_konu = st.text_input("Kaza Konusu")
                
                k_aciklama = st.text_area("Açıklama")
                
                if st.form_submit_button("Kaydet", type="primary"):
                    if k_konu and k_aciklama:
                        df_acc = load_accident_data()
                        new_id = 1 if df_acc.empty else (df_acc['ID'].max() + 1 if 'ID' in df_acc else len(df_acc)+1)
                        
                        new_rec = pd.DataFrame([{
                            'ID': new_id, 'Tarih': k_tarih, 'Personel': k_personel,
                            'Konu': k_konu, 'Aciklama': k_aciklama
                        }])
                        save_accident_data(pd.concat([df_acc, new_rec], ignore_index=True))
                        st.success("Kaza kaydı oluşturuldu.")
                    else:
                        st.warning("Konu ve açıklama giriniz.")

    # ========================================================================
    # TAB 3: İZİN YÖNETİMİ
    # ========================================================================
    with tab3:
        st.subheader("✈️ Personel İzin Takibi")
        
        col_left, col_right = st.columns([1, 2])
        
        # SOL KOLON: İZİN İŞLEMLERİ (EKLE / DÜZENLE)
        with col_left:
            tab_ekle, tab_duzenle = st.tabs(["➕ İzin Ekle", "✏️ Düzenle / Sil"])
            
            # --- TAB: İZİN EKLE ---
            with tab_ekle:
                df_p = load_data()
                
                if df_p.empty:
                    st.warning("Personel listesi boş.")
                else:
                    with st.form("izin_ekle_form", clear_on_submit=True):
                        # Personel Seçimi
                        personel_secim = st.selectbox(
                            "Personel Seç", 
                            df_p.apply(lambda x: f"{int(float(x['ID'])) if pd.notnull(x['ID']) else 0} - {x['Ad Soyad']}", axis=1)
                        )
                        
                        # Tarih Seçimi
                        baslangic = st.date_input("İzin Başlangıç Tarihi", value=datetime.now())
                        bitis = st.date_input("İzin Bitiş Tarihi", value=datetime.now() + timedelta(days=1))
                        
                        aciklama = st.text_area("Açıklama (Opsiyonel)", placeholder="Yıllık izin, Rapor vb.")
                        
                        submitted = st.form_submit_button("İzni Kaydet", type="primary")
                        
                        if submitted:
                            if bitis < baslangic:
                                st.error("Bitiş tarihi başlangıçtan önce olamaz!")
                            else:
                                gun_sayisi = (bitis - baslangic).days + 1
                                
                                df_izin = load_leave_data()
                                new_id = 1 if df_izin.empty else (df_izin['ID'].max() + 1 if 'ID' in df_izin else len(df_izin)+1)
                                
                                new_rec = pd.DataFrame([{
                                    'ID': new_id,
                                    'Personel': personel_secim,
                                    'Baslangic': baslangic,
                                    'Bitis': bitis,
                                    'Gun_Sayisi': gun_sayisi,
                                    'Aciklama': aciklama
                                }])
                                
                                save_leave_data(pd.concat([df_izin, new_rec], ignore_index=True))
                                st.success(f"✅ {gun_sayisi} günlük izin kaydedildi!")

            # --- TAB: DÜZENLE / SİL ---
            with tab_duzenle:
                df_izin_edit = load_leave_data()
                if df_izin_edit.empty:
                    st.info("Düzenlenecek izin kaydı yok.")
                else:
                    # Seçim Listesi Hazırla
                    # Tarihleri string'e çevirerek gösterelim
                    def format_option(row):
                        try:
                            start = pd.to_datetime(row['Baslangic']).strftime('%d.%m.%Y')
                            end = pd.to_datetime(row['Bitis']).strftime('%d.%m.%Y')
                            return f"{int(float(row['ID']))} - {row['Personel'].split(' - ')[1] if ' - ' in str(row['Personel']) else row['Personel']} ({start} - {end})"
                        except:
                            return f"{row['ID']} - {row['Personel']}"

                    secilen_izin_str = st.selectbox(
                        "Düzenlenecek İzni Seçin",
                        df_izin_edit.apply(format_option, axis=1)
                    )
                    
                    if secilen_izin_str:
                        try:
                            secilen_id = int(secilen_izin_str.split(' - ')[0])
                            # Seçilen kaydı bul
                            kayit = df_izin_edit[df_izin_edit['ID'] == secilen_id].iloc[0]
                            
                            st.divider()
                            st.caption(f"Seçili Kayıt ID: {secilen_id}")
                            
                            with st.form("izin_duzenle_form"):
                                # Tarihleri datetime objesine çevir (form için)
                                try:
                                    val_baslangic = pd.to_datetime(kayit['Baslangic']).date()
                                    val_bitis = pd.to_datetime(kayit['Bitis']).date()
                                except:
                                    val_baslangic = datetime.now().date()
                                    val_bitis = datetime.now().date()

                                new_baslangic = st.date_input("Yeni Başlangıç", value=val_baslangic)
                                new_bitis = st.date_input("Yeni Bitiş", value=val_bitis)
                                new_aciklama = st.text_area("Açıklama", value=kayit['Aciklama'] if pd.notna(kayit['Aciklama']) else "")
                                
                                c_up, c_del = st.columns(2)
                                with c_up:
                                    update_btn = st.form_submit_button("🔄 Güncelle", type="primary", use_container_width=True)
                                with c_del:
                                    delete_btn = st.form_submit_button("🗑️ Sil", type="secondary", use_container_width=True)
                                
                                if update_btn:
                                    if new_bitis < new_baslangic:
                                        st.error("Hata: Bitiş tarihi başlangıçtan önce olamaz!")
                                    else:
                                        new_gun = (new_bitis - new_baslangic).days + 1
                                        
                                        # DataFrame güncelle
                                        df_izin_edit.loc[df_izin_edit['ID'] == secilen_id, 'Baslangic'] = new_baslangic
                                        df_izin_edit.loc[df_izin_edit['ID'] == secilen_id, 'Bitis'] = new_bitis
                                        df_izin_edit.loc[df_izin_edit['ID'] == secilen_id, 'Gun_Sayisi'] = new_gun
                                        df_izin_edit.loc[df_izin_edit['ID'] == secilen_id, 'Aciklama'] = new_aciklama
                                        
                                        save_leave_data(df_izin_edit)
                                        st.success("✅ İzin güncellendi!")
                                        st.rerun()
                                        
                                if delete_btn:
                                    # Silme işlemi
                                    df_izin_edit = df_izin_edit[df_izin_edit['ID'] != secilen_id]
                                    save_leave_data(df_izin_edit)
                                    st.success("🗑️ İzin silindi!")
                                    st.rerun()
                        except Exception as e:
                            st.error(f"Bir hata oluştu: {e}")

        # SAĞ KOLON: İZİN LİSTESİ
        with col_right:
            st.markdown("### 📋 İzin Listesi")
            df_izin = load_leave_data()
            
            if not df_izin.empty:
                # Tarihleri formatla
                df_show = df_izin.copy()
                for col in ['Baslangic', 'Bitis']:
                    if col in df_show.columns:
                        df_show[col] = df_show[col].dt.strftime('%Y-%m-%d')
                
                # Durum Kolonu Ekle (Aktif/Gelecek/Geçmiş)
                today = datetime.now().date()
                
                def get_status(row):
                    try:
                        start = pd.to_datetime(row['Baslangic']).date()
                        end = pd.to_datetime(row['Bitis']).date()
                        if start <= today <= end:
                            return "🟢 İZİNDE"
                        elif start > today:
                            return "🟡 GELECEK İZİN"
                        else:
                            return "⚪ GEÇMİŞ"
                    except:
                        return "-"

                if 'Baslangic' in df_izin.columns:
                    df_show['Durum'] = df_izin.apply(get_status, axis=1)
                
                # Tabloyu göster (Önce aktifler)
                df_show = df_show.sort_values(by='Baslangic', ascending=False)
                st.dataframe(
                    df_show[['Durum', 'Personel', 'Baslangic', 'Bitis', 'Gun_Sayisi', 'Aciklama']], 
                    use_container_width=True, 
                    height=500
                )
            else:
                st.info("Henüz kayıtlı izin yok.")

    # ========================================================================
    # TAB 4: RAPORLAR
    # ========================================================================
    with tab4:
        c1, c2 = st.columns(2)
        
        with c1:
            st.subheader("👷 Personel Listesi")
            df_per = load_data()
            if not df_per.empty:
                st.dataframe(df_per, use_container_width=True, height=400)
                st.download_button("📥 Excel İndir", df_to_excel(df_per), f"Personel_{datetime.now().date()}.xlsx")
            else:
                st.info("Veri yok.")
        
        with c2:
            st.subheader("⚠️ İş Kazaları Listesi")
            df_acc = load_accident_data()
            if not df_acc.empty:
                if 'Tarih' in df_acc.columns:
                    df_acc['Tarih'] = df_acc['Tarih'].dt.strftime('%Y-%m-%d')
                st.dataframe(df_acc, use_container_width=True, height=400)
                st.download_button("📥 Excel İndir", df_to_excel(df_acc), f"Kazalar_{datetime.now().date()}.xlsx")
            else:
                st.info("Kayıt yok.")

if __name__ == "__main__":
    main()
