"""
Script to check GPU availability and configure GPU acceleration
"""
import sys
import subprocess

def check_nvidia_gpu():
    """Check if NVIDIA GPU is available"""
    try:
        result = subprocess.run(['nvidia-smi'], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            print("✅ NVIDIA GPU detected!")
            print(result.stdout)
            return True
        else:
            print("❌ nvidia-smi failed")
            return False
    except FileNotFoundError:
        print("❌ nvidia-smi not found. NVIDIA drivers may not be installed.")
        return False
    except Exception as e:
        print(f"❌ Error checking GPU: {e}")
        return False

def check_ollama_gpu():
    """Check if Ollama is using GPU"""
    try:
        result = subprocess.run(['ollama', 'ps'], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            output = result.stdout
            if 'GPU' in output or 'CUDA' in output:
                print("✅ Ollama is using GPU!")
            elif 'CPU' in output:
                print("⚠️  Ollama is using CPU (not GPU)")
            print(output)
            return True
        else:
            print("❌ Failed to check Ollama status")
            return False
    except FileNotFoundError:
        print("❌ Ollama not found in PATH")
        return False
    except Exception as e:
        print(f"❌ Error checking Ollama: {e}")
        return False

def check_pytorch_cuda():
    """Check if PyTorch can use CUDA"""
    try:
        import torch
        if torch.cuda.is_available():
            print(f"✅ PyTorch CUDA available!")
            print(f"   GPU: {torch.cuda.get_device_name(0)}")
            print(f"   CUDA Version: {torch.version.cuda}")
            print(f"   GPU Memory: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.2f} GB")
            return True
        else:
            print("⚠️  PyTorch CUDA not available (CPU only)")
            return False
    except ImportError:
        print("⚠️  PyTorch not installed")
        return False
    except Exception as e:
        print(f"❌ Error checking PyTorch: {e}")
        return False

def check_faiss_gpu():
    """Check if FAISS GPU is available"""
    try:
        import faiss
        try:
            res = faiss.StandardGpuResources()
            print("✅ FAISS GPU support available!")
            return True
        except:
            print("⚠️  FAISS GPU not available, using CPU")
            return False
    except ImportError:
        print("⚠️  FAISS not installed")
        return False
    except Exception as e:
        print(f"❌ Error checking FAISS: {e}")
        return False

if __name__ == "__main__":
    print("🔍 Checking GPU Acceleration Setup...\n")
    
    print("=" * 60)
    print("1. NVIDIA GPU Check")
    print("=" * 60)
    has_nvidia = check_nvidia_gpu()
    
    print("\n" + "=" * 60)
    print("2. Ollama GPU Usage")
    print("=" * 60)
    check_ollama_gpu()
    
    print("\n" + "=" * 60)
    print("3. PyTorch CUDA Support")
    print("=" * 60)
    check_pytorch_cuda()
    
    print("\n" + "=" * 60)
    print("4. FAISS GPU Support")
    print("=" * 60)
    check_faiss_gpu()
    
    print("\n" + "=" * 60)
    print("📋 Summary & Recommendations")
    print("=" * 60)
    
    if not has_nvidia:
        print("\n❌ No NVIDIA GPU detected or drivers not installed.")
        print("   To enable GPU acceleration:")
        print("   1. Install NVIDIA drivers: https://www.nvidia.com/drivers")
        print("   2. Install CUDA toolkit: https://developer.nvidia.com/cuda-downloads")
        print("   3. Restart your computer")
        print("   4. Ollama will automatically use GPU if available")
    else:
        print("\n✅ GPU detected! Ollama should automatically use it.")
        print("   If Ollama is still using CPU:")
        print("   1. Restart Ollama: Stop and restart 'ollama serve'")
        print("   2. Check CUDA version compatibility")
        print("   3. Verify Ollama was installed with GPU support")

