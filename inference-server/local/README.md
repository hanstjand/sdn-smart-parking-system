# ParkSmart inference on your own computers

Copy this whole folder to each computer, then follow the steps in order (double-click only).

| Folder | When | Double-click |
|---|---|---|
| `step1_setup` | once per computer | `setup_windows.bat`: creates the conda env `parksmart` (PyTorch CUDA, YOLO, FastAPI, Firebase). Last line should say `CUDA GPU: True`. |
| `step2_open_firewall_for_direct` | once per computer, only if you use `run_direct.bat` | `open_firewall.bat`: allows the VM to connect to port 9000 (accept the admin prompt). `close_firewall.bat` closes it again after the demo. |
| `step3_run` | every demo | `run_direct.bat` (fastest; VM connects to this computer) **or** `run_cloudflare.bat` (through a Cloudflare tunnel, no firewall needed). |

The first time a run file starts on a computer it asks once which servers that computer runs
(laptop `1`, lab computer `2 3`, other computer `4`) and saves it in `app\servers.txt`.
After that it starts without questions. Delete `app\servers.txt` to choose again.

The servers only answer under a secret path (`http://IP:9000/<key>/srvN`); the key is created on the
first run and kept in `app\secret.txt`, and the printed VM commands already contain it. Delete
`secret.txt` for a new key. Close the run window after the demo so nothing listens on port 9000.

`app` holds the program (`local_inference.py`), the model (`best.pt`) and the Firebase key
(`serviceAccount.json`, keep private, never commit it).
