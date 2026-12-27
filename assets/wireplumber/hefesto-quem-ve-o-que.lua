local MENUS = {
  "^pactl$", "^PulseAudio Volume Control$", "Volume Control", "^GNOME Settings$",
  "^GNOME Shell", "^Cinnamon", "^MATE", "^Plasma PA$", "^plasmashell$", "^COSMIC", "^cosmic%-",
}

local clientes = ObjectManager { Interest { type = "client" } }
local nos = ObjectManager {
  Interest { type = "node", Constraint { "media.class", "matches", "Audio/*", type = "pw" } },
}
local fluxos = ObjectManager {
  Interest { type = "node", Constraint { "media.class", "matches", "Stream/*/Audio", type = "pw" } },
}
local ditos = {}
local usados = {}
local regras_de_acesso = Conf.get_section_as_json ("access.rules")

local function e_menu (props)
  local nome = tostring (props["application.name"] or "")
  for _, molde in ipairs (MENUS) do
    if nome:find (molde) then
      return true
    end
  end
  return false
end

local function e_da_casa (props)
  return props["client.api"] ~= "pipewire-pulse" or props["hefesto.interno"] ~= nil
end

local function sem_restricao (acesso)
  return acesso == "unrestricted" or acesso == "default"
end

local function base_do_cliente (cliente)
  local props = cliente.properties
  if e_da_casa (props) or not sem_restricao (props["pipewire.access"]) then
    return nil
  end
  for _, chave in ipairs { "pipewire.client.access", "pipewire.access.effective" } do
    if props[chave] ~= nil and not sem_restricao (props[chave]) then
      return nil
    end
  end
  for _, chave in ipairs { "pipewire.sec.flatpak", "pipewire.snap.id", "pipewire.access.portal.app_id" } do
    if props[chave] ~= nil then
      return nil
    end
  end
  if regras_de_acesso == nil then
    return "all"
  end
  props["access"] = props["pipewire.access"]
  local com_regra = JsonUtils.match_rules_update_properties (regras_de_acesso, props)
  if com_regra["permission_manager_name"] ~= nil or not sem_restricao (com_regra["access"]) then
    return nil
  end
  return com_regra["default_permissions"] or "all"
end

local function da_placa (props, classe)
  local nome = tostring (props["node.name"] or "")
  return props["media.class"] == classe and nome:find ("^alsa_") ~= nil
      and nome:lower ():find ("dualsense") ~= nil and nome:find ("HEFESTO") == nil
end

local function retrato ()
  local r = { crus = {}, vozes = {}, crus_ao_todo = 0, caixas = 0,
              hapticas = {}, placas = {}, microfones = {}, pecas = {} }
  for no in nos:iterate () do
    local props = no.properties
    local nome = tostring (props["node.name"] or "")
    local id = no["bound-id"]
    local voz = nome:match ("^hefesto_mic_voz_(.+)$")
    local cru = nome:match ("^hefesto_mic_(.+)$")
    if voz then
      r.vozes[voz] = true
    elseif cru then
      r.crus[id] = cru
      r.crus_ao_todo = r.crus_ao_todo + 1
      table.insert (r.pecas, id)
    elseif nome:find ("^hefesto_som_") then
      r.caixas = r.caixas + 1
    elseif nome:find ("^hefesto_haptica_") or nome:find ("^alsa_output%..*HEFESTO") then
      table.insert (r.hapticas, id)
      table.insert (r.pecas, id)
    elseif da_placa (props, "Audio/Sink") then
      table.insert (r.placas, id)
      table.insert (r.pecas, id)
    elseif da_placa (props, "Audio/Source") then
      table.insert (r.microfones, id)
      table.insert (r.pecas, id)
    end
  end
  return r
end

local function o_que_some (r, props)
  local some = {}
  if r.crus_ao_todo >= #r.microfones then
    for _, id in ipairs (r.microfones) do
      some[id] = true
    end
  end
  if e_menu (props) then
    for id, marca in pairs (r.crus) do
      if r.vozes[marca] then
        some[id] = true
      end
    end
    for _, id in ipairs (r.hapticas) do
      some[id] = true
    end
    if r.caixas >= #r.placas then
      for _, id in ipairs (r.placas) do
        some[id] = true
      end
    end
  end
  return some
end

local function acertar (cliente, r)
  local dono = cliente["bound-id"]
  local base = base_do_cliente (cliente)
  if base == nil then
    return
  end
  local some = o_que_some (r, cliente.properties)
  for _, uso in pairs (usados) do
    if uso.cliente == dono then
      some[uso.no] = nil
    end
  end
  local antes = ditos[dono] or {}
  local agora = {}
  local mudou = {}
  for _, id in ipairs (r.pecas) do
    agora[id] = some[id] and "-" or base
    if antes[id] ~= agora[id] then
      mudou[id] = agora[id]
    end
  end
  ditos[dono] = agora
  if next (mudou) ~= nil then
    cliente:update_permissions (mudou)
  end
end

local function acertar_todos ()
  local r = retrato ()
  for cliente in clientes:iterate () do
    acertar (cliente, r)
  end
end

clientes:connect ("object-added", function (_, cliente)
  acertar (cliente, retrato ())
end)
clientes:connect ("object-removed", function (_, cliente)
  ditos[cliente["bound-id"]] = nil
end)
nos:connect ("object-added", acertar_todos)
nos:connect ("object-removed", acertar_todos)

fluxos:connect ("object-removed", function (_, fluxo)
  if usados[fluxo["bound-id"]] then
    usados[fluxo["bound-id"]] = nil
    acertar_todos ()
  end
end)

SimpleEventHook {
  name = "hefesto/mostrar-o-no-que-o-fluxo-usa",
  after = "linking/prepare-link",
  before = "linking/link-target",
  interests = { EventInterest { Constraint { "event.type", "=", "select-target" } } },
  execute = function (event)
    local alvo = event:get_data ("target")
    local fluxo = event:get_subject ():get_associated_proxy ("node")
    local no = alvo and alvo:get_associated_proxy ("node")
    local dono = fluxo and tonumber (fluxo.properties["client.id"])
    if not no or not dono then
      return
    end
    usados[fluxo["bound-id"]] = { cliente = dono, no = no["bound-id"] }
    for cliente in clientes:iterate () do
      if cliente["bound-id"] == dono then
        acertar (cliente, retrato ())
      end
    end
  end
}:register ()

nos:activate ()
clientes:activate ()
fluxos:activate ()
