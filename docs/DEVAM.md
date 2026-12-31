# GrudgeLap: devam talimatı

Yeni bir thread bu dosyayı okuyup buradaki talimatla devam eder. Sahibin yapıştıracağı tek satır:

> GrudgeLap'e devam: https://github.com/korayorhun/GrudgeLap/blob/main/docs/DEVAM.md dosyasını oku (yerelde C:\_app\_tools\GrudgeLap\docs\DEVAM.md) ve oradaki talimatla devam et.

## Talimat

1. **Bu proje kişiseldir ve her şeyden bağımsız ilerler.** Başka projeler için yazılmış skill, mod ve kuralları burada kullanma. Bu repo dışındaki hiçbir projeye, depoya ya da sisteme dokunma ve oralara bu projeyle ilgili bir şey yazma. Geçici dosyalar ve kayıtlar için yerel bir log klasörü kullanılabilir.
2. **Repo:** yerelde `C:\_app\_tools\GrudgeLap`; yoksa https://github.com/korayorhun/GrudgeLap oraya klonlanır. **Her yeni klonda ilk iş**, ilk commit'ten önce, git kimliği yalnız bu repo için ayarlanır; genel git ayarına dokunulmaz: `git config --local user.name "Koray Orhun"` ve `git config --local user.email "246248547+korayorhun@users.noreply.github.com"`. Eksik araçlar README'nin "Build from source" bölümündeki gibi kurulur. Bu repoda commit, push ve GitHub Release yetkin var; bu yetki başka hiçbir repoya geçmez.
3. **İlk iş isterleri oku:** [ISTERLER.md](ISTERLER.md). İsterler, durumları, açık işler ve çalışma kuralları orada; 11. bölümdeki kurallara uy.
4. **İsterleri güncel tut:** sahip yeni bir istek verince önce ISTERLER.md'ye satır olarak ekle. İş bitip yayınlanınca o satırın durumunu ve sürümünü güncelle ve aynı commit'le gönder.
5. **Kurallar:**
   - Oyunu her zaman gizli ve sessiz çalıştır: Unreal `-RenderOffScreen -NoSound` (ses kaydı gerekiyorsa `-GlpMute`) ve `t.MaxFPS 60`; Godot (yalnız dünyayı dışa aktarırken) `--audio-driver Dummy --position -32000,-32000 -- --invisible`. Koşu Windows'a soru da sordurmaz (ISTERLER R6): paketlenmiş oyun ağ kapısı dinlemez (`tools\package.ps1` denetler); sahip yokken ekranda soru birikmemeli.
   - Tek sürüm Unreal (sahibin 14 Kasım 2026 kararı, ISTERLER H9): geliştirme yalnız `unreal/` ile ortak `physics/` ve `audio/` içinde. `game/` (Godot) dondurulmuştur; ISTERLER bölüm 12'deki taşıma listesi bitene kadar kaynak ve dünya dışa aktarım aracı olarak durur.
   - Her iş bitince derle, test et ve yeni sürüm olarak yayınla: `tools\release.ps1 -Version x.y.z -NotesFile <notlar.md> -NoStores` (PowerShell 7; paketleme `tools\package.ps1`, kurulum Inno Setup 6). **Gece çalışırken de öyle:** biten sürüm, sabah onayı beklenmeden yayınlanır (sahibin 31 Aralık 2026 sözü). Yayınlanan oyun Unreal sürümüdür; oyun kendiliğinden güncelleme aramaz ve indirmez (ISTERLER R5).
   - Sürümler şimdilik ayrı bir çalışma ağacından çıkar: `C:\_app\_tools\GrudgeLap-wt-time`, `release.ps1 ... -ContentAsCooked`. Ana kopyada yarım bir görsel iş kaydedilmemiş duruyor (ISTERLER bölüm 10, madde 81) ve oyunun içeriği (`unreal\Content`, git'te değil) orada onunla karışık. 0.98.0'dan beri yayınlanan içeriğin pişmiş hâli (`unreal\Saved\Cooked`) yalnız o ağaçta, `GrudgeLap-wt-sets`'te ve yayınlanmış paketlerdedir: silinmez.
   - Güncelleyici, kurulum ya da paketleme değişirse paketlenmiş oyunla uçtan uca dene (adımlar `unreal/README.md` "Packaging and release"): yerel sunucu (`GRUDGELAP_UPDATE_FEED`), `GRUDGELAP_UPDATE_UNATTENDED=1`, sınama kurulumu (`/DTestBuild`, kendi AppId'si, `GRUDGELAP_UPDATE_APPID`). Sahibin kurulu kopyasına dokunma.
   - Model ve ses yalnız CC0 ya da CC BY olur ve kaynağı güvenilir olur; her kaynak [THIRD_PARTY.md](../THIRD_PARTY.md)'de anılır. Sahibin 8 Kasım 2026 izniyle ("izin veriyorum"; oyun ücretsiz) BlendSwap'in "Fan Art" işaretli (ticari kullanım yasak) CC BY ve CC BY-SA modelleri de kullanılabilir; kısıtları THIRD_PARTY.md'de yazılır (ISTERLER A8).
   - Cevaplar Türkçe, kısa ve madde madde.
6. **Başlarken:** ISTERLER.md'nin 10. bölümündeki açık işleri kısaca özetle. Sahip yeni bir istek verirse onunla başla.

Bu talimat değişirse bu dosya güncellenir; yeni thread hep buradaki son hâli okur.
