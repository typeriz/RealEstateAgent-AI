$path = "backend\app\core\config.py"
$content = [System.IO.File]::ReadAllText($path)
$old = 'cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]'
$new = 'cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:3001", "http://127.0.0.1:3001"]'
$content = $content.Replace($old, $new)
[System.IO.File]::WriteAllText($path, $content)
write-host "CORS Updated"
