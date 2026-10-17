/*
 * AAP embed loader. Include on your page and mount a panel:
 *
 *   <div id="aap"></div>
 *   <script src="https://YOUR-AAP-HOST/embed.js"></script>
 *   <script>
 *     AAP.mount(document.getElementById('aap'), {
 *       // Ask YOUR server for a one-time token (it calls POST /api/v1/embed/tokens
 *       // with the embed key secret — never put the secret in the browser).
 *       getToken: () => fetch('/your-backend/aap-token').then((r) => r.json()).then((j) => j.token),
 *       resource: 'orders',   // optional: resource id or slug to open first
 *       lang: 'fr',           // optional: en | fr | ar
 *       theme: 'light',       // optional: light | dark | system
 *     })
 *   </script>
 */
;(function () {
  'use strict'
  var script = document.currentScript
  var defaultOrigin = script ? new URL(script.src).origin : window.location.origin

  function mount(element, options) {
    if (!element) throw new Error('AAP.mount: element is required')
    options = options || {}
    var origin = options.origin || defaultOrigin
    var iframe = document.createElement('iframe')
    var query = options.resource ? '?resource=' + encodeURIComponent(options.resource) : ''
    iframe.src = origin + '/embed' + query
    iframe.title = options.title || 'AAP'
    iframe.style.width = '100%'
    iframe.style.border = '0'
    iframe.style.minHeight = (options.minHeight || 480) + 'px'
    iframe.setAttribute('allow', 'clipboard-write')

    function token() {
      if (typeof options.getToken === 'function') return Promise.resolve(options.getToken())
      return Promise.resolve(options.token)
    }

    function init() {
      token().then(function (value) {
        if (!value) throw new Error('AAP.mount: no token')
        // Target the AAP origin only: the token never goes anywhere else.
        iframe.contentWindow.postMessage(
          {
            type: 'aap:init',
            token: value,
            resource: options.resource,
            lang: options.lang,
            theme: options.theme,
          },
          origin,
        )
      })
    }

    function onMessage(event) {
      if (event.origin !== origin || event.source !== iframe.contentWindow) return
      var data = event.data || {}
      if (data.type === 'aap:ready') init()
      else if (data.type === 'aap:resize' && options.autoHeight !== false)
        iframe.style.height = data.height + 'px'
      else if (data.type === 'aap:expired') {
        if (typeof options.onExpired === 'function') options.onExpired()
        if (typeof options.getToken === 'function') iframe.src = iframe.src // reload, then re-init
      }
    }

    window.addEventListener('message', onMessage)
    element.appendChild(iframe)
    return {
      iframe: iframe,
      destroy: function () {
        window.removeEventListener('message', onMessage)
        iframe.remove()
      },
    }
  }

  window.AAP = { mount: mount }
})()
