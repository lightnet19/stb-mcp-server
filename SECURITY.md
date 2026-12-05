# Kebijakan Keamanan

## Versi yang didukung
Hanya rilis terbaru (0.3.x). Versi 0.1.x memiliki kerentanan injeksi perintah dan tidak lagi didukung.

## Melaporkan kerentanan
Gunakan **GitHub Security Advisories** (tab *Security → Report a vulnerability*) pada repositori ini. Jangan membuka
issue publik untuk kerentanan. Targetkan respons awal ≤ 7 hari.

## Cakupan
Server ini secara desain memberi agen akses ke mesin Anda. Mode `admin` setara akses shell sesuai hak user SSH.
Laporan yang relevan: pelarian dari validasi/quoting, kebocoran rahasia melewati redaksi, bypass mode akses,
penurunan keamanan SSH. Bukan kerentanan: pengaman `stb_execute` yang dapat dielakkan (didokumentasikan sebagai bukan batas keamanan).
