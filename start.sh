#!/bin/bash
cd "$(dirname "$0")"
source venv/bin/activate

# 杀掉旧进程
lsof -ti :8000 | xargs kill -9 2>/dev/null
pkill -f "cloudflared tunnel" 2>/dev/null
sleep 1

echo "🎓 启动答题系统服务..."
python3 main.py &
sleep 3

echo "🌐 启动外网隧道..."
cloudflared tunnel --url http://localhost:8000 --no-autoupdate > /tmp/cf_tunnel.log 2>&1 &

# 等待拿到公网地址
for i in $(seq 1 20); do
  PUBLIC_URL=$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' /tmp/cf_tunnel.log 2>/dev/null | head -1)
  [ -n "$PUBLIC_URL" ] && break
  sleep 1
done

LOCAL_IP=$(ifconfig | grep "inet " | grep -v 127.0.0.1 | awk '{print $2}' | head -1)

echo ""
echo "================================================"
echo "  ✅ 系统已启动！"
echo ""
echo "  🏠 内网地址：http://$LOCAL_IP:8000"
echo "  🌐 外网地址：$PUBLIC_URL"
echo ""
echo "  管理后台账号：admin / admin123"
echo "  答题链接示例：$PUBLIC_URL/quiz/1"
echo "================================================"
echo ""
echo "注意：外网地址每次启动会变化，请重新分享给答题者"
echo "按 Ctrl+C 停止服务"
wait
