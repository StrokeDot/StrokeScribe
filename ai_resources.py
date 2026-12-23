"""Read-only advisory resource checks. Values are GiB, shown as GB like Windows."""
from __future__ import annotations
import math,os,subprocess
from pathlib import Path
DEFAULTS=dict(enabled=True,ram_gb=8.,vram_gb=2.,stall_seconds=30.)

def limits(settings=None):
    settings=settings if isinstance(settings,dict) else {}
    out=dict(DEFAULTS)
    out['enabled']=settings.get('enabled',True) is not False
    for key,ceiling in (('ram_gb',1024.),('vram_gb',256.),('stall_seconds',3600.)):
        try:
            value=float(settings.get(key,out[key]))
            if math.isfinite(value):out[key]=max(0.,min(ceiling,value))
        except (TypeError,ValueError):pass
    out['stall_seconds']=max(5.,out['stall_seconds'])
    return out

def ram_free_total_gb():
    """(available, total) normal memory of this PC now, or None."""
    try:
        if os.name=='nt':
            import ctypes
            class Status(ctypes.Structure):
                _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(name,ctypes.c_ulonglong) for name in
                    ('total','available','page_total','page_available','virtual_total','virtual_available','extended')]
            status=Status();status.length=ctypes.sizeof(status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):return None
            return status.available/1024**3,status.total/1024**3
        values=dict(line.split(':',1) for line in Path('/proc/meminfo').read_text().splitlines() if ':' in line)
        return tuple(float(values[key].split()[0])/1024**2 for key in ('MemAvailable','MemTotal'))
    except (OSError,KeyError,ValueError,AttributeError):return None

def ram_available_gb():
    reading=ram_free_total_gb()
    return reading[0] if reading else None

def ram_used_gb():
    """HENRY II: (used, total) normal memory, for the bar beside the graphics memory."""
    reading=ram_free_total_gb()
    return (reading[1]-reading[0],reading[1]) if reading and reading[1]>0 else None

def gpu_available_gb():
    # Match ComfyUI's default first visible CUDA device, rather than warning
    # about an unrelated GPU. No monitoring utility is required.
    visible=os.environ.get('CUDA_VISIBLE_DEVICES','0').split(',')[0].strip()
    if not visible or visible=='-1':return None
    try:
        result=subprocess.run(['nvidia-smi','--id='+visible,'--query-gpu=memory.free,memory.total',
                    '--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=1.5,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode:return None
        free,total=(float(x.strip()) for x in result.stdout.strip().splitlines()[0].split(','))
        if not all(math.isfinite(v) for v in (free,total)) or not 0<=free<=total or total<=0:return None
        return free/1024
    except (OSError,ValueError,IndexError,subprocess.TimeoutExpired):return None

_nvml=None                 # None: not tried yet, False: not there

def gpu_used_gb():
    """HENRY II: (used, total) graphics memory of the whole card now, or None."""
    memory=_card_memory()
    return (memory.used/1024**3,memory.total/1024**3) if memory else None

def gpu_free_gb():
    memory=_card_memory()
    return memory.free/1024**3 if memory else None

def _card_memory():
    """The driver's own reading of the card, or None.

    Asked straight from the NVIDIA driver's own library: under a millisecond and no program is
    started, so it can be read while a picture is being made."""
    global _nvml
    visible=os.environ.get('CUDA_VISIBLE_DEVICES','0').split(',')[0].strip()
    if _nvml is False or not visible.isdigit():return None
    import ctypes
    try:
        if _nvml is None:
            # The driver's copy by its full path, never one that lies in some other folder.
            name=(Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'nvml.dll' if os.name=='nt' else 'libnvidia-ml.so.1')
            library=ctypes.CDLL(str(name))
            if library.nvmlInit_v2():raise OSError('NVML did not start')
            _nvml=library
        class Memory(ctypes.Structure):
            _fields_=[('version',ctypes.c_uint)]+[(key,ctypes.c_ulonglong) for key in ('total','reserved','free','used')]
        # Version 2 leaves out what the driver keeps for itself, like nvidia-smi (and so OpenLab).
        card,memory=ctypes.c_void_p(),Memory(version=ctypes.sizeof(Memory)|2<<24)
        if _nvml.nvmlDeviceGetHandleByIndex_v2(ctypes.c_uint(int(visible)),ctypes.byref(card)):return None
        if _nvml.nvmlDeviceGetMemoryInfo_v2(card,ctypes.byref(memory)) or not 0<memory.used<=memory.total:return None
        return memory
    except (OSError,AttributeError,ValueError):
        _nvml=False
        return None

def probe():
    return dict(ram_gb=ram_available_gb(),gpu_gb=gpu_available_gb())

# HENRY II (after MindLab's memory.rs, with numbers for picture models from the engine log): does a
# model fit in what is free right now? The engine keeps 3 GB of the card free for the work itself
# (ai_engine.reserve_vram_gb) and leaves what does not fit beside it in normal memory.
WORK=3.                # graphics memory the engine does not fill with the model
ROOM=1.5               # with this much beside the picture model it still runs at its usual speed
ENGINE_RAM=2.          # the engine program itself, when it still has to start
KEEP_RAM=4.            # left for Windows and your open programs

def judge(size,metrics,engine_running=False):
    """'fits', 'slow' (part runs in normal memory) or 'no' (would fill the PC).

    size: dict(total=all files of the model, core=the picture model alone), in GiB."""
    vram,ram=metrics.get('gpu_gb'),metrics.get('ram_gb')
    if vram is None or ram is None:return 'fits'         # not measured: never refuse on a guess
    spill=size['total']+(0. if engine_running else ENGINE_RAM)-max(0.,vram-WORK)
    if spill>0 and spill>ram-KEEP_RAM:return 'no'
    return 'fits' if size['core']+ROOM<=vram else 'slow'

def needed(size,metrics,engine_running=False):
    """How much must be free in all, graphics and normal memory together, before it may start."""
    return size['total']+(0. if engine_running else ENGINE_RAM)+min(WORK,max(0.,metrics['gpu_gb']))+KEEP_RAM

def quick_probe():
    """Like probe(), but under a millisecond (no program is started): for a live display."""
    return dict(ram_gb=ram_available_gb(),gpu_gb=gpu_free_gb())

def explain(verdict,size,metrics,engine_running=False):
    if verdict=='fits':return ''
    vram,ram=metrics['gpu_gb'],metrics['ram_gb']
    if verdict=='slow':
        return (f"Slower this time: only {vram:.0f} GB of graphics memory is free, "
                f"so part of {size['name']} runs in normal memory.")
    need=needed(size,metrics,engine_running)
    return (f"Not started, to protect your PC: {size['name']} needs about {need:.0f} GB of free memory in total, "
            f"with some left for Windows, and {vram+ram:.0f} GB is free now ({vram:.0f} GB graphics, {ram:.0f} GB "
            "normal). Close a heavy program (Blender, for example), or use a smaller model.")

def smaller(size,options,metrics,engine_running=False):
    """The best smaller choice that fits now: whole on the card first, then the same model, then the biggest."""
    found=[(judge(o,metrics,engine_running),o) for o in options if o['total']<size['total']]
    found=[(v=='fits',o.get('model')==size.get('model'),o['total'],o) for v,o in found if v!='no']
    return max(found,key=lambda x:x[:3])[3] if found else None

def describe(metrics):
    def value(key):
        v=metrics.get(key)
        return f'{v:.1f} GB available' if isinstance(v,(int,float)) and math.isfinite(v) and v>=0 else 'measurement unavailable'
    return 'System RAM: '+value('ram_gb')+' • Dedicated GPU memory: '+value('gpu_gb')

def warning_for(metrics,settings=None):
    cfg=limits(settings)
    if not cfg['enabled']:return ''
    low=[]
    for key,threshold,label in (('ram_gb',cfg['ram_gb'],'system RAM'),('gpu_gb',cfg['vram_gb'],'dedicated GPU memory')):
        value=metrics.get(key)
        if isinstance(value,(int,float)) and math.isfinite(value) and 0<=value<threshold:
            low.append(f'{label}: {value:.1f} GB available (warning below {threshold:g} GB)')
    if not low:return ''
    return ('Low available memory — '+ '; '.join(low)+'. Consider saving work, then close memory-heavy applications. '
            'You can generate anyway. These are advisory limits, not a prediction of model requirements.')
