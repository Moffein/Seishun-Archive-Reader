// Characters breathe, their halos float and they blink, as in the game: its clip Idle_01 under the one of the face, and
// Eye_Close over both. Used by the stories (weather.js) and the Student Info popup (student.js), each with a canvas of
// its own. Until a character's files are here, and with this turned off, the page shows the still of it.
;(() => {
  const castPath = '/cast/'
  // The stills show the middle of each clip. Starting there too, nobody jumps when the files arrive.
  const middle = (clip, time) => clip.duration / 2 + time

  window.castRigs = (canvas, gl) => {
    const models = new Map() // What is read from the files of a character: { atlas, data }, or { failed }.
    let renderer, context

    async function load(name, model) {
      const base = castPath + name
      const [atlasFile, binary] = await Promise.all([fetch(base + '.atlas'), fetch(base + '.skel')])
      if (!atlasFile.ok || !binary.ok) throw Error('Missing portrait data')
      const atlas = new spine.TextureAtlas(await atlasFile.text())
      const sheets = await Promise.all(atlas.pages.map(async page => {
        const name = page.name.replace(/\.png$/i, '').toLowerCase()
        if (!/^[a-z0-9_-]+$/.test(name)) throw Error('Invalid portrait sheet name')
        const sheet = new Image()
        sheet.src = castPath + name + '.webp'
        await sheet.decode()
        return sheet
      }))
      const reader = new spine.SkeletonBinary(new spine.AtlasAttachmentLoader(atlas))
      const data = reader.readSkeletonData(new Uint8Array(await binary.arrayBuffer()))
      if (models.get(name) !== model) return
      context ??= new spine.ManagedWebGLRenderingContext(gl)
      renderer ??= new spine.SceneRenderer(canvas, context)
      // Like the stills: transparent parts of a sheet must not colour the edges.
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true)
      atlas.pages.forEach((page, i) => page.setTexture(new spine.GLTexture(context, sheets[i])))
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false)
      Object.assign(model, { atlas, data })
    }

    function modelOf(name) {
      let model = models.get(name)
      if (model) models.delete(name)
      else {
        model = {}
        load(name, model).catch(error => {
          model.failed = true
          console.warn('Using still portrait for ' + name, error)
        })
      }
      models.set(name, model)
      return model
    }

    function forget(keep, limit) {
      for (const [name, model] of models) {
        if (models.size <= limit) return
        if (keep.has(name)) continue
        models.delete(name)
        model.atlas?.dispose()
      }
    }

    const create = (model, time) => {
      const { data } = models.get(model)
      return {
        model, start: time, skeleton: new spine.Skeleton(data),
        idle: data.findAnimation('Idle_01') ?? data.findAnimation('00'),
      }
    }

    function turn(rig, face, time) {
      const { data } = models.get(rig.model)
      // Only the neutral face blinks, 01 or that of another outfit (S2_01).
      const close = /^(S\d+_)?01$/.test(face) && data.findAnimation('Eye_Close_' + face)
      rig.face = face
      rig.since = time
      rig.expression = data.findAnimation(face) ?? data.findAnimation('01')
      rig.blink = close && close.duration > 0 ? { clip: close, at: blinking(close.duration) } : null
    }

    // Draw a character over all of the current framebuffer, in the same crop of 1664 units as Portrait.Render.
    // Textures keep the top in row zero, so they are drawn `flipped`.
    function draw(rig, face, time, width, height, flipped) {
      if (rig.face !== face) turn(rig, face, time)
      gl.viewport(0, 0, width, height)
      gl.clearColor(0, 0, 0, 0)
      gl.clear(gl.COLOR_BUFFER_BIT)
      const { skeleton, idle, expression, blink } = rig
      const pose = (clip, time) =>
        clip.apply(skeleton, -1, time, true, null, 1, spine.MixBlend.replace, spine.MixDirection.mixIn)
      skeleton.setToSetupPose()
      if (idle) pose(idle, middle(idle, time - rig.start))
      if (expression) pose(expression, middle(expression, time - rig.since))
      const shut = blink?.at(time - rig.since)
      if (shut != null) pose(blink.clip, shut)
      skeleton.updateWorldTransform(spine.Physics.pose)
      renderer.camera.position.set(0, 832, 0)
      renderer.camera.setViewport(1664 * width / height, flipped ? -1664 : 1664)
      renderer.begin()
      renderer.drawSkeleton(skeleton, true)
      renderer.end()
    }

    return { models, modelOf, forget, create, draw }
  }
})()
