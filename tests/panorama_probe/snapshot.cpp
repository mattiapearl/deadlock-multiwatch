// Window-only diagnostic. Writes one PNG to stdout, with no desktop fallback.
// snapshot.exe <pid> <hwnd> [left top width height]
#define NOMINMAX
#include <windows.h>
#include <d3d11.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.direct3d11.interop.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>
#include <winrt/Windows.Graphics.Imaging.h>
#include <winrt/Windows.Storage.Streams.h>
#include <fcntl.h>
#include <io.h>
#include <cstdio>
#include <vector>

#pragma comment(lib, "windowsapp.lib")
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "d3d11.lib")

namespace dx = winrt::Windows::Graphics::DirectX;
using namespace winrt::Windows::Graphics::Capture;
using namespace winrt::Windows::Graphics::Imaging;
using namespace winrt::Windows::Storage::Streams;

static bool matches(HWND window, DWORD pid) {
    DWORD owner = 0;
    return pid && GetWindowThreadProcessId(window, &owner) && owner == pid
           && IsWindowVisible(window) && !IsIconic(window);
}

static unsigned long number(const char* value) {
    char* end = nullptr;
    auto n = strtoul(value, &end, 10);
    if (!*value || *end || *value == '-' || n == ULONG_MAX) throw winrt::hresult_invalid_argument();
    return n;
}

int main(int argc, char** argv) try {
    if (argc != 3 && argc != 7) throw winrt::hresult_invalid_argument();
    const auto pid = number(argv[1]);
    const auto window = reinterpret_cast<HWND>(static_cast<uintptr_t>(number(argv[2])));
    if (!matches(window, pid)) throw winrt::hresult_error(E_HANDLE, L"Window owner or visibility changed");
    winrt::init_apartment(winrt::apartment_type::multi_threaded);
    if (!GraphicsCaptureSession::IsSupported()) throw winrt::hresult_error(E_NOTIMPL, L"WGC unavailable");

    GraphicsCaptureItem item{nullptr};
    const auto interop = winrt::get_activation_factory<GraphicsCaptureItem, IGraphicsCaptureItemInterop>();
    winrt::check_hresult(interop->CreateForWindow(window, winrt::guid_of<GraphicsCaptureItem>(), winrt::put_abi(item)));
    winrt::com_ptr<ID3D11Device> d3d;
    winrt::check_hresult(D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr,
        D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION, d3d.put(), nullptr, nullptr));
    winrt::com_ptr<IInspectable> device;
    winrt::check_hresult(CreateDirect3D11DeviceFromDXGIDevice(d3d.as<IDXGIDevice>().get(), device.put()));
    const auto size = item.Size();
    auto pool = Direct3D11CaptureFramePool::CreateFreeThreaded(device.as<dx::Direct3D11::IDirect3DDevice>(),
        dx::DirectXPixelFormat::B8G8R8A8UIntNormalized, 2, size);
    auto session = pool.CreateCaptureSession(item);
    session.IsCursorCaptureEnabled(false);
    session.StartCapture();
    const auto deadline = GetTickCount64() + 1800;
    Direct3D11CaptureFrame frame{nullptr};
    while (!frame && GetTickCount64() < deadline && matches(window, pid)) {
        Sleep(8);
        frame = pool.TryGetNextFrame();
    }
    if (!frame || !matches(window, pid) || frame.ContentSize() != size)
        throw winrt::hresult_error(E_FAIL, L"Missing frame or window changed");
    auto bitmap = SoftwareBitmap::CreateCopyFromSurfaceAsync(frame.Surface(), BitmapAlphaMode::Ignore).get();
    frame.Close();
    session.Close();
    pool.Close();

    InMemoryRandomAccessStream stream;
    auto encoder = BitmapEncoder::CreateAsync(BitmapEncoder::PngEncoderId(), stream).get();
    encoder.SetSoftwareBitmap(bitmap);
    if (argc == 7) {
        const auto x = number(argv[3]), y = number(argv[4]), w = number(argv[5]), h = number(argv[6]);
        if (!w || !h || uint64_t(x) + w > unsigned(size.Width) || uint64_t(y) + h > unsigned(size.Height))
            throw winrt::hresult_invalid_argument();
        encoder.BitmapTransform().Bounds({x, y, w, h});
    }
    encoder.FlushAsync().get();
    DataReader reader(stream.GetInputStreamAt(0));
    const auto length = static_cast<uint32_t>(stream.Size());
    if (!length || reader.LoadAsync(length).get() != length) throw winrt::hresult_error(E_FAIL, L"Short PNG");
    std::vector<uint8_t> bytes(length);
    reader.ReadBytes(bytes);
    _setmode(_fileno(stdout), _O_BINARY);
    return fwrite(bytes.data(), 1, bytes.size(), stdout) == bytes.size() ? 0 : 1;
} catch (const winrt::hresult_error& e) {
    fwprintf(stderr, L"Window capture: %08X %s\n", static_cast<unsigned>(e.code()), e.message().c_str());
    return 1;
}
