#define COBJMACROS
#define INITGUID
#include <windows.h>
#include <initguid.h>
#include <setupapi.h>
#include <cfgmgr32.h>
#include <hidsdi.h>
#include <devpkey.h>
#include <ks.h>
#include <ksmedia.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <functiondiscoverykeys_devpkey.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

#define VID_SONY 0x054C
#define TAXA 48000
#define MAX_CONTROLES 64

typedef struct {
    DEVINST no;
    GUID container;
    int tem_container;
    HANDLE hid;
    IMMDevice *saida;
    IAudioClient *cliente;
    IAudioRenderClient *entrega;
    UINT32 cabe;
    double fase_do_som, fase_da_haptica, som_hz, haptica_hz;
    unsigned long postos, faltas;
    HRESULT erro;
    char nome[256], id[512];
} Controle;

static Controle controles[MAX_CONTROLES];
static int quantos, dos_hids, todos;
static FILE *caderno;

static void texto(const WCHAR *de, char *para, size_t n)
{
    size_t i = 0;
    for (; *de && i + 1 < n; de++)
        para[i++] = (*de < 32 || *de > 126 || *de == '"' || *de == '\\') ? '_' : (char)*de;
    para[i] = 0;
}

static void achar_os_controles(void)
{
    GUID hid;
    HidD_GetHidGuid(&hid);
    HDEVINFO set = SetupDiGetClassDevsW(&hid, NULL, NULL, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    SP_DEVICE_INTERFACE_DATA itf = {sizeof(itf)};
    for (DWORD i = 0; quantos < MAX_CONTROLES && SetupDiEnumDeviceInterfaces(set, NULL, &hid, i, &itf); i++) {
        BYTE buf[sizeof(SP_DEVICE_INTERFACE_DETAIL_DATA_W) + 1024];
        SP_DEVICE_INTERFACE_DETAIL_DATA_W *det = (SP_DEVICE_INTERFACE_DETAIL_DATA_W *)buf;
        SP_DEVINFO_DATA dev = {sizeof(dev)};
        HIDD_ATTRIBUTES at = {sizeof(at)};
        DEVPROPTYPE tipo;
        det->cbSize = sizeof(*det);
        if (!SetupDiGetDeviceInterfaceDetailW(set, &itf, det, sizeof(buf), NULL, &dev))
            continue;
        HANDLE h = CreateFileW(det->DevicePath, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                               NULL, OPEN_EXISTING, 0, NULL);
        if (h == INVALID_HANDLE_VALUE)
            continue;
        if (!HidD_GetAttributes(h, &at) || at.VendorID != VID_SONY) {
            CloseHandle(h);
            continue;
        }
        Controle *c = &controles[quantos++];
        c->hid = h;
        c->no = dev.DevInst;
        c->tem_container = SetupDiGetDevicePropertyW(set, &dev, &DEVPKEY_Device_ContainerId, &tipo,
                                                     (PBYTE)&c->container, sizeof(GUID), NULL, 0)
                           && tipo == DEVPROP_TYPE_GUID;
    }
    SetupDiDestroyDeviceInfoList(set);
}

static int nome_do_no(DEVINST no, char *para, size_t n)
{
    WCHAR cru[512];
    para[0] = 0;
    if (CM_Get_Device_IDW(no, cru, 512, 0) != CR_SUCCESS)
        return 0;
    texto(cru, para, n);
    return 1;
}

static void procurar_o_som_do_pai(void)
{
    static const GUID audio = {0x6994ad04, 0x93ef, 0x11d0, {0xa3, 0xcc, 0x00, 0xa0, 0xc9, 0x22, 0x31, 0x96}};
    HDEVINFO set = SetupDiGetClassDevsW(&audio, NULL, NULL, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    for (int j = 0; j < dos_hids; j++) {
        Controle *c = &controles[j];
        SP_DEVICE_INTERFACE_DATA itf = {sizeof(itf)};
        DEVINST subida[8];
        char nome[512];
        int altura = 0, do_container = 0, do_pai = 0, total = 0;
        subida[altura++] = c->no;
        nome_do_no(c->no, nome, sizeof(nome));
        fprintf(caderno, "{\"prova\":\"no\",\"controle\":%d,\"altura\":0,\"nome\":\"%s\"}\n", j + 1, nome);
        while (altura < 8) {
            CONFIGRET r = CM_Get_Parent(&subida[altura], subida[altura - 1], 0);
            if (r != CR_SUCCESS) {
                fprintf(caderno, "{\"prova\":\"topo\",\"controle\":%d,\"altura\":%d,\"porque\":%lu}\n",
                        j + 1, altura, (unsigned long)r);
                break;
            }
            nome_do_no(subida[altura], nome, sizeof(nome));
            fprintf(caderno, "{\"prova\":\"no\",\"controle\":%d,\"altura\":%d,\"nome\":\"%s\"}\n",
                    j + 1, altura, nome);
            altura++;
        }
        for (DWORD i = 0; SetupDiEnumDeviceInterfaces(set, NULL, &audio, i, &itf); i++) {
            BYTE buf[sizeof(SP_DEVICE_INTERFACE_DETAIL_DATA_W) + 1024];
            SP_DEVICE_INTERFACE_DETAIL_DATA_W *det = (SP_DEVICE_INTERFACE_DETAIL_DATA_W *)buf;
            SP_DEVINFO_DATA dev = {sizeof(dev)};
            DEVPROPTYPE tipo;
            DEVINST pai = 0;
            GUID container;
            int igual, irmao = 0;
            det->cbSize = sizeof(*det);
            if (!SetupDiGetDeviceInterfaceDetailW(set, &itf, det, sizeof(buf), NULL, &dev))
                continue;
            total++;
            igual = c->tem_container
                    && SetupDiGetDevicePropertyW(set, &dev, &DEVPKEY_Device_ContainerId, &tipo, (PBYTE)&container,
                                                 sizeof(GUID), NULL, 0)
                    && tipo == DEVPROP_TYPE_GUID && IsEqualGUID(&container, &c->container);
            if (CM_Get_Parent(&pai, dev.DevInst, 0) != CR_SUCCESS)
                pai = 0;
            for (int a = 1; a < altura; a++)
                irmao |= subida[a] == dev.DevInst || (pai && subida[a] == pai && a < altura - 1);
            do_container += igual;
            do_pai += irmao;
            if (!j || igual || irmao) {
                nome_do_no(dev.DevInst, nome, sizeof(nome));
                fprintf(caderno, "{\"prova\":\"ks\",\"controle\":%d,\"nome\":\"%s\",\"container\":%d,\"pai\":%d}\n",
                        j + 1, nome, igual, irmao);
            }
        }
        fprintf(caderno, "{\"prova\":\"casou\",\"controle\":%d,\"entradas\":%d,\"container\":%d,\"pai\":%d}\n",
                j + 1, total, do_container, do_pai);
    }
    SetupDiDestroyDeviceInfoList(set);
}

static void ler_a_saida(IMMDevice *dev, char *nome, size_t n, GUID *container, int *tem)
{
    IPropertyStore *ps;
    PROPVARIANT v;
    nome[0] = 0;
    *tem = 0;
    if (FAILED(IMMDevice_OpenPropertyStore(dev, STGM_READ, &ps)))
        return;
    PropVariantInit(&v);
    if (SUCCEEDED(IPropertyStore_GetValue(ps, (const PROPERTYKEY *)&DEVPKEY_Device_ContainerId, &v)) && v.vt == VT_CLSID) {
        *container = *v.puuid;
        *tem = 1;
    }
    PropVariantClear(&v);
    if (SUCCEEDED(IPropertyStore_GetValue(ps, (const PROPERTYKEY *)&DEVPKEY_Device_FriendlyName, &v)) && v.vt == VT_LPWSTR)
        texto(v.pwszVal, nome, n);
    PropVariantClear(&v);
    IPropertyStore_Release(ps);
}

static void guardar(Controle *c, IMMDevice *dev, const char *nome, const char *id)
{
    c->saida = dev;
    IMMDevice_AddRef(dev);
    strcpy(c->nome, nome);
    strcpy(c->id, id);
}

static void casar_com_as_saidas(void)
{
    IMMDeviceEnumerator *en;
    IMMDeviceCollection *col;
    UINT n = 0;
    if (FAILED(CoCreateInstance(&CLSID_MMDeviceEnumerator, NULL, CLSCTX_ALL, &IID_IMMDeviceEnumerator, (void **)&en)))
        return;
    if (SUCCEEDED(IMMDeviceEnumerator_EnumAudioEndpoints(en, eRender, DEVICE_STATE_ACTIVE, &col))) {
        IMMDeviceCollection_GetCount(col, &n);
        for (UINT i = 0; i < n; i++) {
            IMMDevice *dev;
            GUID container;
            char nome[256], id[512] = "";
            int tem, dono = -1, guardada = 0;
            WCHAR *cru = NULL;
            if (FAILED(IMMDeviceCollection_Item(col, i, &dev)))
                continue;
            ler_a_saida(dev, nome, sizeof(nome), &container, &tem);
            if (SUCCEEDED(IMMDevice_GetId(dev, &cru))) {
                texto(cru, id, sizeof(id));
                CoTaskMemFree(cru);
            }
            for (int j = 0; tem && j < dos_hids; j++) {
                Controle *c = &controles[j];
                if (!c->tem_container || !IsEqualGUID(&c->container, &container))
                    continue;
                dono = j + 1;
                if (c->saida)
                    continue;
                guardar(c, dev, nome, id);
                guardada = 1;
                break;
            }
            if (!guardada && todos && quantos < MAX_CONTROLES)
                guardar(&controles[quantos++], dev, nome, id);
            fprintf(caderno, "{\"prova\":\"saida\",\"nome\":\"%s\",\"controle\":%d}\n", nome, dono);
            IMMDevice_Release(dev);
        }
        IMMDeviceCollection_Release(col);
    }
    IMMDeviceEnumerator_Release(en);
}

static void abrir(Controle *c, int do_hid)
{
    WAVEFORMATEX *dela = NULL;
    WAVEFORMATEXTENSIBLE f = {0};
    f.Format.wFormatTag = WAVE_FORMAT_EXTENSIBLE;
    f.Format.nChannels = 4;
    f.Format.nSamplesPerSec = TAXA;
    f.Format.wBitsPerSample = 32;
    f.Format.nBlockAlign = 16;
    f.Format.nAvgBytesPerSec = TAXA * 16;
    f.Format.cbSize = sizeof(f) - sizeof(f.Format);
    f.Samples.wValidBitsPerSample = 32;
    f.dwChannelMask = KSAUDIO_SPEAKER_QUAD;
    f.SubFormat = KSDATAFORMAT_SUBTYPE_IEEE_FLOAT;
    if (!c->saida) {
        c->erro = E_NOINTERFACE;
        return;
    }
    c->erro = IMMDevice_Activate(c->saida, &IID_IAudioClient, CLSCTX_ALL, NULL, (void **)&c->cliente);
    if (SUCCEEDED(c->erro) && !do_hid)
        c->erro = IAudioClient_GetMixFormat(c->cliente, &dela);
    if (SUCCEEDED(c->erro))
        c->erro = IAudioClient_Initialize(c->cliente, AUDCLNT_SHAREMODE_SHARED, 0, 1000000, 0,
                                          dela ? dela : &f.Format, NULL);
    CoTaskMemFree(dela);
    if (SUCCEEDED(c->erro))
        c->erro = IAudioClient_GetBufferSize(c->cliente, &c->cabe);
    if (SUCCEEDED(c->erro))
        c->erro = IAudioClient_GetService(c->cliente, &IID_IAudioRenderClient, (void **)&c->entrega);
}

static void encher(Controle *c, int do_hid)
{
    UINT32 cheio = 0;
    BYTE *dados;
    if (FAILED(c->erro))
        return;
    HRESULT r = IAudioClient_GetCurrentPadding(c->cliente, &cheio);
    UINT32 livre = SUCCEEDED(r) && cheio < c->cabe ? c->cabe - cheio : 0;
    if (SUCCEEDED(r) && livre)
        r = IAudioRenderClient_GetBuffer(c->entrega, livre, &dados);
    if (FAILED(r)) {
        c->faltas++;
        c->erro = r;
        return;
    }
    if (!livre)
        return;
    float *f = (float *)dados;
    for (UINT32 q = 0; do_hid && q < livre; q++) {
        f[4 * q] = f[4 * q + 1] = (float)(0.25 * sin(c->fase_do_som));
        f[4 * q + 2] = f[4 * q + 3] = (float)(0.5 * sin(c->fase_da_haptica));
        c->fase_do_som += 2 * M_PI * c->som_hz / TAXA;
        c->fase_da_haptica += 2 * M_PI * c->haptica_hz / TAXA;
    }
    IAudioRenderClient_ReleaseBuffer(c->entrega, livre, do_hid ? 0 : AUDCLNT_BUFFERFLAGS_SILENT);
    c->postos += livre;
}

int main(int argc, char **argv)
{
    double segundos = argc > 1 ? atof(argv[1]) : 3.0;
    caderno = fopen(argc > 2 ? argv[2] : "toque.txt", "wb");
    if (!caderno)
        return 2;
    setvbuf(caderno, NULL, _IONBF, 0);
    CoInitializeEx(NULL, COINIT_MULTITHREADED);
    todos = argc > 3 && !strcmp(argv[3], "todos");
    achar_os_controles();
    dos_hids = quantos;
    casar_com_as_saidas();
    procurar_o_som_do_pai();
    for (int i = 0; i < quantos; i++) {
        controles[i].som_hz = i < dos_hids ? 700.0 + 200.0 * i : 0;
        controles[i].haptica_hz = i < dos_hids ? 100.0 + 50.0 * i : 0;
        abrir(&controles[i], i < dos_hids);
        fprintf(caderno, "{\"prova\":\"abriu\",\"controle\":%d,\"do_hid\":%d,\"nome\":\"%s\",\"haptica_hz\":%.0f,"
               "\"erro\":\"%08lx\"}\n", i + 1, i < dos_hids, controles[i].nome, controles[i].haptica_hz,
               (unsigned long)controles[i].erro);
    }
    for (int i = 0; i < quantos; i++) {
        encher(&controles[i], i < dos_hids);
        if (SUCCEEDED(controles[i].erro))
            controles[i].erro = IAudioClient_Start(controles[i].cliente);
    }
    fprintf(caderno, "{\"prova\":\"tocando\",\"controles\":%d}\n", quantos);
    DWORD fim = GetTickCount() + (DWORD)(segundos * 1000);
    while ((LONG)(fim - GetTickCount()) > 0) {
        for (int i = 0; i < quantos; i++)
            encher(&controles[i], i < dos_hids);
        Sleep(10);
    }
    for (int i = 0; i < quantos; i++) {
        Controle *c = &controles[i];
        UINT64 onde = 0;
        IAudioClock *relogio;
        if (c->cliente && SUCCEEDED(IAudioClient_GetService(c->cliente, &IID_IAudioClock, (void **)&relogio))) {
            IAudioClock_GetPosition(relogio, &onde, NULL);
            IAudioClock_Release(relogio);
        }
        fprintf(caderno, "{\"prova\":\"toque\",\"controle\":%d,\"nome\":\"%s\",\"id\":\"%s\",\"som_hz\":%.0f,\"haptica_hz\":%.0f,"
               "\"postos\":%lu,\"andou\":%llu,\"erro\":\"%08lx\"}\n",
               i + 1, c->nome, c->id, c->som_hz, c->haptica_hz, c->postos, (unsigned long long)onde, (unsigned long)c->erro);
        if (c->cliente)
            IAudioClient_Stop(c->cliente);
    }
    fprintf(caderno, "{\"prova\":\"fim\"}\n");
    return 0;
}
