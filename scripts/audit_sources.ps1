<#
.SYNOPSIS
    EduIntel Phase 1 数据源可行性审计脚本 (Windows PowerShell + curl.exe)
.DESCRIPTION
    使用系统自带 curl.exe (支持现代 TLS/HTTP2) 礼貌地检测候选网站可达性、重定向、robots.txt、
    页面标题、关键业务信号及登录/验证码提示。不绕过任何登录、验证码或反爬限制。
    结果输出至 data/source_audit_raw.json。
#>
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = "Continue"

$targets = @(
    @{ id = "xdf_gz_home";      brand = "new_oriental"; name = "广州新东方官网";           url = "https://gz.xdf.cn/" },
    @{ id = "xdf_gz_map";       brand = "new_oriental"; name = "广州新东方校区地图专题";   url = "https://gz.xdf.cn/zhuanti/ynmap/index.html" },
    @{ id = "xdf_souke";        brand = "new_oriental"; name = "新东方搜课平台";           url = "https://souke.xdf.cn/" },
    @{ id = "xdf_main";         brand = "new_oriental"; name = "新东方总站";               url = "https://www.xdf.cn/" },
    @{ id = "xinghuo_home";     brand = "xinghuo";      name = "星火教育官网";             url = "https://www.xinghuo100.com/" },
    @{ id = "ef_home";          brand = "ef";           name = "英孚教育中国官网";         url = "https://www.ef.com.cn/" },
    @{ id = "ef_kids";          brand = "ef";           name = "英孚青少儿英语入口";       url = "https://www.ef.com.cn/englishfirst/kids/" },
    @{ id = "keedu_home";       brand = "third_party";  name = "课edu第三方平台";          url = "https://www.keedu.cn/" },
    @{ id = "jiaoyubao_home";   brand = "third_party";  name = "教育宝第三方平台";         url = "https://www.jiaoyubao.cn/" },
    @{ id = "jiaoyubao_gz";     brand = "third_party";  name = "教育宝-广州站";            url = "https://gz.jiaoyubao.cn/" }
)

$ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
$tmpBody = Join-Path $env:TEMP "eduintel_audit_body.tmp"

function Invoke-CurlProbe {
    param([string]$Url, [int]$MaxTime = 12)
    if (Test-Path $tmpBody) { Remove-Item $tmpBody -Force -ErrorAction SilentlyContinue }
    $meta = & curl.exe -sS -L --compressed --max-time $MaxTime -A $ua -H "Accept-Language: zh-CN,zh;q=0.9,en;q=0.8" -o $tmpBody -w "%{http_code}|%{url_effective}|%{content_type}|%{size_download}" $Url 2>&1
    $exitCode = $LASTEXITCODE
    $metaStr = ($meta | Out-String).Trim()
    $bytes = [byte[]]@()
    if (Test-Path $tmpBody) {
        $bytes = [System.IO.File]::ReadAllBytes($tmpBody)
    }
    if ($exitCode -ne 0) {
        return @{ ok = $false; status = $null; final_url = $null; content_type = $null; size = 0; bytes = $bytes; error = $metaStr }
    }
    $parts = $metaStr -split "\|", 4
    $code = 0
    [void][int]::TryParse($parts[0], [ref]$code)
    return @{
        ok           = $true
        status       = $code
        final_url    = if ($parts.Length -gt 1) { $parts[1] } else { $Url }
        content_type = if ($parts.Length -gt 2) { $parts[2] } else { "" }
        size         = $bytes.Length
        bytes        = $bytes
        error        = $null
    }
}

function Decode-HtmlBody {
    param([byte[]]$Bytes, [string]$ContentType)
    if ($null -eq $Bytes -or $Bytes.Length -eq 0) { return "" }
    $charset = "utf-8"
    if ($ContentType -match "charset=([^\s;]+)") {
        $charset = $Matches[1].Trim('"').Trim("'")
    } else {
        $asciiHead = [System.Text.Encoding]::ASCII.GetString($Bytes, 0, [Math]::Min(2048, $Bytes.Length))
        if ($asciiHead -match 'charset=["'']?([a-zA-Z0-9\-]+)') {
            $charset = $Matches[1]
        }
    }
    try {
        return [System.Text.Encoding]::GetEncoding($charset).GetString($Bytes)
    } catch {
        return [System.Text.Encoding]::UTF8.GetString($Bytes)
    }
}

$robotsCache = @{}
$results = @()

foreach ($t in $targets) {
    $uri = [System.Uri]$t.url
    $origin = "$($uri.Scheme)://$($uri.Host)"

    if (-not $robotsCache.ContainsKey($origin)) {
        $r = Invoke-CurlProbe -Url "$origin/robots.txt" -MaxTime 8
        $rText = Decode-HtmlBody -Bytes $r.bytes -ContentType $r.content_type
        $rSnippet = if ($r.ok -and $rText) {
            $s = (($rText -split "`r?`n" | Select-Object -First 12) -join " | ")
            $s.Substring(0, [Math]::Min(260, $s.Length))
        } else {
            $r.error
        }
        $robotsCache[$origin] = @{ status = $r.status; snippet = $rSnippet }
        Start-Sleep -Milliseconds 300
    }

    $p = Invoke-CurlProbe -Url $t.url -MaxTime 12
    $html = Decode-HtmlBody -Bytes $p.bytes -ContentType $p.content_type
    $title = $null
    if ($html -match "<title[^>]*>([\s\S]*?)</title>") {
        $title = ($Matches[1] -replace "\s+", " ").Trim()
    }

    $signals = [ordered]@{
        has_guangzhou   = [bool]($html -match "广州|guangzhou")
        has_campus      = [bool]($html -match "校区|学习中心|教学点|中心地址")
        has_english     = [bool]($html -match "英语|English|KET|PET|剑桥")
        has_kids_youth  = [bool]($html -match "少儿|青少|小学|初中|高中|素养|3-18|K12")
        has_class_info  = [bool]($html -match "班号|开课|开班|课表|课时|剩余名额|报班")
        has_price       = [bool]($html -match "学费|价格|¥|￥|\d{3,5}元")
        has_login_hint  = [bool]($html -match "请登录|扫码登录|账号登录|login")
        has_captcha     = [bool]($html -match "验证码|captcha|滑动验证|安全验证|人机验证")
        looks_spa       = [bool](($html.Length -lt 6000) -and ($html -match 'id="app"|id="root"|__NEXT_DATA__|__NUXT__|window\.__'))
    }

    $rec = [ordered]@{
        id             = $t.id
        brand          = $t.brand
        name           = $t.name
        url            = $t.url
        checked_at_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
        http_status    = $p.status
        final_url      = $p.final_url
        content_type   = $p.content_type
        body_bytes     = $p.size
        title          = $title
        robots_status  = $robotsCache[$origin].status
        robots_snippet = $robotsCache[$origin].snippet
        signals        = $signals
        error          = $p.error
    }

    $results += [PSCustomObject]$rec
    Write-Output ("[{0}] {1} -> HTTP {2} | Bytes: {3} | Final: {4} | Title: {5} | Err: {6}" -f $rec.id, $rec.name, $rec.http_status, $rec.body_bytes, $rec.final_url, $rec.title, $rec.error)
    Start-Sleep -Milliseconds 500
}

if (Test-Path $tmpBody) { Remove-Item $tmpBody -Force -ErrorAction SilentlyContinue }
$dataDir = Join-Path (Split-Path $PSScriptRoot -Parent) "data"
if (-not (Test-Path $dataDir)) { New-Item -ItemType Directory -Path $dataDir | Out-Null }
$outPath = Join-Path $dataDir "source_audit_raw.json"
$results | ConvertTo-Json -Depth 5 | Set-Content -Path $outPath -Encoding UTF8
Write-Output "`nSaved raw audit JSON to: $outPath"
