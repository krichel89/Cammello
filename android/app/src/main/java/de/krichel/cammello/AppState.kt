package de.krichel.cammello

import android.content.Context
import de.krichel.cammello.data.Db
import de.krichel.cammello.data.MediaRepo
import de.krichel.cammello.data.Photo
import de.krichel.cammello.data.Prefs
import de.krichel.cammello.data.WorkflowStore

/** One shared state for the activities of the app process. */
object AppState {
    lateinit var prefs: Prefs
    lateinit var db: Db
    lateinit var media: MediaRepo
    lateinit var workflows: WorkflowStore

    /** Everything in the open folder (or the picked files). */
    var photos: List<Photo> = emptyList()

    /** What the grid shows under the current filter - the viewer pages through this. */
    var view: List<Photo> = emptyList()

    var filter = 0

    private var ready = false

    fun init(ctx: Context) {
        if (ready) return
        val app = ctx.applicationContext
        prefs = Prefs(app); db = Db(app); media = MediaRepo(app); workflows = WorkflowStore(app)
        workflows.load()
        ready = true
    }

    /** Filters of the culling grid, in dropdown order. */
    val FILTERS = listOf("All", "Not rejected", "Picks", "1★ and up", "2★ and up", "3★ and up",
        "4★ and up", "5★", "Rejected", "Upload queue")

    fun applyFilter() {
        view = photos.filter {
            when (filter) {
                1 -> it.flag >= 0
                2 -> it.flag > 0
                in 3..7 -> it.rating >= filter - 2
                8 -> it.flag < 0
                9 -> it.queued
                else -> true
            }
        }
    }

    val queue get() = photos.filter { it.queued }
}
