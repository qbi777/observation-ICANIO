import os
import socket
import subprocess
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

@api_view(["GET"])
@permission_classes([AllowAny])
def debug_info(request):

    # # 🔐 SIMPLE SECURITY (MANDATORY)
    # if request.headers.get("X-DEBUG-KEY") != "pulse_debug_123":
    #     return Response({"error": "Unauthorized"}, status=403)

    data = {}

    # -------------------------------
    # 🖥️ Server / Container Info
    # -------------------------------
    data["hostname"] = socket.gethostname()

    try:
        data["ip"] = socket.gethostbyname(socket.gethostname())
    except:
        data["ip"] = "Not available"

    # Container ID
    try:
        with open("/etc/hostname") as f:
            data["container_id"] = f.read().strip()
    except:
        data["container_id"] = "Not available"

    # -------------------------------
    # 📄 requirements.txt
    # -------------------------------
    try:
        with open("requirements.txt") as f:
            data["requirements"] = f.read()
    except Exception as e:
        data["requirements_error"] = str(e)

    # -------------------------------
    # 🔐 .env (⚠️ BE CAREFUL)
    # -------------------------------
    try:
        env_data = {}
        with open(".env") as f:
            for line in f:
                if "=" in line:
                    key, value = line.strip().split("=", 1)

                    # ❗ Hide sensitive values
                    if any(x in key.lower() for x in ["password", "secret", "key", "token"]):
                        env_data[key] = "****"
                    else:
                        env_data[key] = value

        data["env"] = env_data

    except Exception as e:
        data["env_error"] = str(e)

    # -------------------------------
    # 📜 Logs (IMPORTANT 🔥)
    # -------------------------------
    try:
        logs = subprocess.check_output(
            ["tail", "-n", "100", "/proc/1/fd/1"]
        ).decode()

        data["logs"] = logs

    except Exception as e:
        data["logs_error"] = str(e)

    # -------------------------------
    # 🐳 Docker Process Info
    # -------------------------------
    try:
        ps = subprocess.check_output(["ps", "aux"]).decode()
        data["processes"] = ps[:2000]  # limit size
    except:
        data["process_error"] = "Not available"

    return Response(data)