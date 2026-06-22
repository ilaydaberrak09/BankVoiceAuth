using System;
using System.Net.Http;
using System.Text;
using System.Threading.Tasks;
using Newtonsoft.Json;

namespace BankingApp
{
    class Program
    {
        private static readonly HttpClient httpClient = new HttpClient();
        private static readonly string apiBaseUrl = "http://127.0.0.1:8000";

        static async Task Main(string[] args)
        {
            Console.WriteLine("🏦 BankVoiceAuth - C# Bankacılık Uygulaması");
            Console.WriteLine("=============================================");

            while (true)
            {
                ShowMainMenu();
                var choice = Console.ReadLine();

                switch (choice)
                {
                    case "1":
                        await RegisterUser();
                        break;
                    case "2":
                        await EnrollVoice();
                        break;
                    case "3":
                        await VerifyVoice();
                        break;
                    case "4":
                        await VerifyOTP();
                        break;
                    case "5":
                        await RequestTransfer();
                        break;
                    case "6":
                        await CheckUserStatus();
                        break;
                    case "7":
                        await CheckAPIHealth();
                        break;
                    case "0":
                        Console.WriteLine("👋 Çıkış yapılıyor...");
                        return;
                    default:
                        Console.WriteLine("❌ Geçersiz seçim!");
                        break;
                }

                Console.WriteLine("\nDevam etmek için Enter'a basın...");
                Console.ReadLine();
                Console.Clear();
            }
        }

        static void ShowMainMenu()
        {
            Console.WriteLine("\n📋 Ana Menü:");
            Console.WriteLine("1. 👤 Yeni Müşteri Kaydı");
            Console.WriteLine("2. 🎤 Ses Biyometrisi Kaydı");
            Console.WriteLine("3. 🔍 Ses Doğrulama");
            Console.WriteLine("4. 🔐 Güvenlik Kodu Doğrulama");
            Console.WriteLine("5. 💰 Para Transfer İsteği");
            Console.WriteLine("6. 📊 Müşteri Durumu");
            Console.WriteLine("7. 🏥 Sistem Durumu Kontrolü");
            Console.WriteLine("0. 🚪 Çıkış");
            Console.Write("\nSeçiminizi yapın: ");
        }

        static async Task RegisterUser()
        {
            Console.WriteLine("\n👤 Yeni Müşteri Kaydı");
            Console.WriteLine("=======================");

            Console.Write("Müşteri ID: ");
            var userId = Console.ReadLine();

            Console.Write("Telefon Numarası: ");
            var phone = Console.ReadLine();

            Console.Write("E-posta Adresi (opsiyonel): ");
            var email = Console.ReadLine();

            var userData = new
            {
                user_id = userId,
                phone = phone,
                email = email ?? ""
            };

            try
            {
                var response = await httpClient.PostAsync(
                    $"{apiBaseUrl}/users/register",
                    new StringContent(JsonConvert.SerializeObject(userData), Encoding.UTF8, "application/json")
                );

                if (response.IsSuccessStatusCode)
                {
                    var result = await response.Content.ReadAsStringAsync();
                    Console.WriteLine($"✅ {result}");
                }
                else
                {
                    Console.WriteLine($"❌ Hata: {response.StatusCode}");
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"❌ Hata: {ex.Message}");
            }
        }

        static async Task EnrollVoice()
        {
            Console.WriteLine("\n🎤 Ses Biyometrisi Kaydı");
            Console.WriteLine("==========================");

            Console.Write("Müşteri ID: ");
            var userId = Console.ReadLine();

            Console.Write("Ses Kayıt Süresi (saniye, varsayılan 5): ");
            var durationStr = Console.ReadLine();
            var duration = int.TryParse(durationStr, out var dur) ? dur : 5;

            Console.Write("Ses Örnek Sayısı (varsayılan 3): ");
            var samplesStr = Console.ReadLine();
            var samples = int.TryParse(samplesStr, out var samp) ? samp : 3;

            try
            {
                var formData = new FormUrlEncodedContent(new[]
                {
                    new KeyValuePair<string, string>("user_id", userId!),
                    new KeyValuePair<string, string>("duration", duration.ToString()),
                    new KeyValuePair<string, string>("samples", samples.ToString())
                });

                var response = await httpClient.PostAsync($"{apiBaseUrl}/voice/enroll", formData);

                if (response.IsSuccessStatusCode)
                {
                    var result = await response.Content.ReadAsStringAsync();
                    Console.WriteLine($"✅ {result}");
                }
                else
                {
                    Console.WriteLine($"❌ Hata: {response.StatusCode}");
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"❌ Hata: {ex.Message}");
            }
        }

        static async Task VerifyVoice()
        {
            Console.WriteLine("\n🔍 Ses Doğrulama");
            Console.WriteLine("=================");

            Console.Write("Müşteri ID: ");
            var userId = Console.ReadLine();

            Console.Write("Transfer Tutarı (TL): ");
            var amountStr = Console.ReadLine();
            if (!decimal.TryParse(amountStr, out var amount))
            {
                Console.WriteLine("❌ Geçersiz tutar! Lütfen sayısal değer girin.");
                return;
            }

            Console.Write("Ses Kayıt Süresi (saniye, varsayılan 5): ");
            var durationStr = Console.ReadLine();
            var duration = int.TryParse(durationStr, out var dur) ? dur : 5;

            Console.Write("Doğrulama Yöntemi (totp/sms, varsayılan totp): ");
            var otpProvider = Console.ReadLine() ?? "totp";

            try
            {
                var formData = new FormUrlEncodedContent(new[]
                {
                    new KeyValuePair<string, string>("user_id", userId!),
                    new KeyValuePair<string, string>("amount", amount.ToString()),
                    new KeyValuePair<string, string>("duration", duration.ToString()),
                    new KeyValuePair<string, string>("otp_provider", otpProvider)
                });

                var response = await httpClient.PostAsync($"{apiBaseUrl}/voice/verify", formData);

                if (response.IsSuccessStatusCode)
                {
                    var result = await response.Content.ReadAsStringAsync();
                    Console.WriteLine($"✅ {result}");
                }
                else
                {
                    Console.WriteLine($"❌ Hata: {response.StatusCode}");
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"❌ Hata: {ex.Message}");
            }
        }

        static async Task VerifyOTP()
        {
            Console.WriteLine("\n🔐 Güvenlik Kodu Doğrulama");
            Console.WriteLine("============================");

            Console.Write("Müşteri ID: ");
            var userId = Console.ReadLine();

            Console.Write("Güvenlik Kodu (OTP): ");
            var code = Console.ReadLine();

            Console.Write("Doğrulama Yöntemi (totp/sms, varsayılan totp): ");
            var provider = Console.ReadLine() ?? "totp";

            var otpData = new
            {
                user_id = userId,
                code = code,
                provider = provider
            };

            try
            {
                var response = await httpClient.PostAsync(
                    $"{apiBaseUrl}/otp/verify",
                    new StringContent(JsonConvert.SerializeObject(otpData), Encoding.UTF8, "application/json")
                );

                if (response.IsSuccessStatusCode)
                {
                    var result = await response.Content.ReadAsStringAsync();
                    Console.WriteLine($"✅ {result}");
                }
                else
                {
                    Console.WriteLine($"❌ Hata: {response.StatusCode}");
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"❌ Hata: {ex.Message}");
            }
        }

        static async Task RequestTransfer()
        {
            Console.WriteLine("\n💰 Para Transfer İsteği");
            Console.WriteLine("=======================");

            Console.Write("Müşteri ID: ");
            var userId = Console.ReadLine();

            Console.Write("Transfer Tutarı (TL): ");
            var amountStr = Console.ReadLine();
            if (!decimal.TryParse(amountStr, out var amount))
            {
                Console.WriteLine("❌ Geçersiz tutar! Lütfen sayısal değer girin.");
                return;
            }

            Console.Write("Alıcı Hesap Numarası: ");
            var recipient = Console.ReadLine();

            Console.Write("Transfer Açıklaması (opsiyonel): ");
            var description = Console.ReadLine();

            var transferData = new
            {
                user_id = userId,
                amount = amount,
                recipient_account = recipient,
                description = description ?? ""
            };

            try
            {
                var response = await httpClient.PostAsync(
                    $"{apiBaseUrl}/transfer/request",
                    new StringContent(JsonConvert.SerializeObject(transferData), Encoding.UTF8, "application/json")
                );

                if (response.IsSuccessStatusCode)
                {
                    var result = await response.Content.ReadAsStringAsync();
                    Console.WriteLine($"✅ {result}");
                }
                else
                {
                    Console.WriteLine($"❌ Hata: {response.StatusCode}");
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"❌ Hata: {ex.Message}");
            }
        }

        static async Task CheckUserStatus()
        {
            Console.WriteLine("\n📊 Müşteri Durumu");
            Console.WriteLine("==================");

            Console.Write("Müşteri ID: ");
            var userId = Console.ReadLine();

            try
            {
                var response = await httpClient.GetAsync($"{apiBaseUrl}/users/{userId}/status");

                if (response.IsSuccessStatusCode)
                {
                    var result = await response.Content.ReadAsStringAsync();
                    Console.WriteLine($"✅ {result}");
                }
                else
                {
                    Console.WriteLine($"❌ Hata: {response.StatusCode}");
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"❌ Hata: {ex.Message}");
            }
        }

        static async Task CheckAPIHealth()
        {
            Console.WriteLine("\n🏥 Sistem Durumu Kontrolü");
            Console.WriteLine("=========================");

            try
            {
                var response = await httpClient.GetAsync($"{apiBaseUrl}/health");

                if (response.IsSuccessStatusCode)
                {
                    var result = await response.Content.ReadAsStringAsync();
                    Console.WriteLine($"✅ Sistem Çalışıyor: {result}");
                }
                else
                {
                    Console.WriteLine($"❌ Sistem Sorunu: {response.StatusCode}");
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"❌ Bağlantı Hatası: {ex.Message}");
            }
        }
    }
}
